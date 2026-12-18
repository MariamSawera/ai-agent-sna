CREATE TABLE notes (id SERIAL PRIMARY KEY, content TEXT NOT NULL, created_at TIMESTAMP DEFAULT now());
CREATE TABLE history (id SERIAL PRIMARY KEY, request TEXT, tools TEXT, response TEXT, created_at TIMESTAMP DEFAULT now());
GRANT SELECT, INSERT ON notes, history TO aiuser;
GRANT USAGE ON SEQUENCE notes_id_seq, history_id_seq TO aiuser;
