import ast, json, operator, os
import psycopg2, requests
from flask import Flask, Response, jsonify, request

app = Flask(__name__)
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

def db(sql, args=(), fetch=False):
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn, conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall() if fetch else None
    finally:
        conn.close()

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.USub: operator.neg}

def calculate(expression):
    def ev(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        raise ValueError("only + - * / and numbers are allowed")
    return str(ev(ast.parse(expression[:200], mode="eval").body))

def save_note(text):
    db("INSERT INTO notes (content) VALUES (%s)", (text,))
    return "Note saved."

def list_notes():
    rows = db("SELECT content FROM notes ORDER BY id DESC LIMIT 10", fetch=True)
    return "\n".join(r[0] for r in rows) or "No notes yet."

TOOLS = {"calculate": calculate, "save_note": save_note, "list_notes": list_notes}

def spec(name, desc, arg=None):
    fn = {"name": name, "description": desc}
    if arg:  # tools without arguments must not send an empty parameters object
        fn["parameters"] = {"type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]}
    return {"type": "function", "function": fn}

SPECS = [spec("calculate", "Evaluate arithmetic", "expression"),
         spec("save_note", "Save a note for the user", "text"),
         spec("list_notes", "List saved notes")]

def llm(messages):
    r = requests.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["GEMINI_API_KEY"]},
        json={"model": MODEL, "messages": messages, "tools": SPECS}, timeout=60)
    if not r.ok:
        app.logger.error('Gemini error %s: %s', r.status_code, r.text[:500])
    r.raise_for_status()
    return r.json()["choices"][0]["message"]

def run_agent(text):
    messages = [{"role": "system", "content": "You are a helpful agent. Use tools for maths and notes. Reply in plain text."},
                {"role": "user", "content": text}]
    used = []
    for _ in range(5):
        msg = llm(messages)
        calls = msg.get("tool_calls")
        if not calls:
            return msg.get("content") or "", used
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
                result = TOOLS[name](**args)
                used.append(name)
            except Exception as e:
                result = f"Tool error: {e}"
            messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": name, "content": result})
    return "The agent could not finish the task.", used

@app.before_request
def auth():
    a = request.authorization
    if not a or a.password != os.environ["APP_PASSWORD"]:
        return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="agent"'})

@app.post("/api/agent")
def agent():
    text = ((request.get_json(silent=True) or {}).get("message") or "").strip()[:1000]
    if not text:
        return jsonify(error="message is required"), 400
    try:
        reply, used = run_agent(text)
    except requests.RequestException as e:
        app.logger.error('LLM error: %r', e)
        return jsonify(error="LLM API request failed"), 502
    db("INSERT INTO history (request, tools, response) VALUES (%s,%s,%s)",
       (text, ", ".join(used), reply))
    return jsonify(reply=reply, tools=used)

@app.get("/api/history")
def history():
    rows = db("SELECT request, tools, response, created_at FROM history ORDER BY id DESC LIMIT 10", fetch=True)
    return jsonify([dict(request=r[0], tools=r[1], response=r[2], time=str(r[3])) for r in rows])

@app.get("/")
def home():
    return app.send_static_file("index.html")
