# Agentic AI System on AWS

**System and Network Administration – BSIT Part IV**
**Student:** Mariam Sawera | **Roll No:** 2k23/IT/74 | **Submitted to:** Sir Bilal

A cloud-hosted agentic AI application running on an Ubuntu server on AWS EC2. A language model (Google Gemini) reads a user's instruction, decides which tool to use, runs it, and writes the final answer. The project covers cloud setup, networking, Linux administration, database integration and security.

## Features

The agent can choose between three tools:

| Tool | What it does |
| --- | --- |
| `calculate` | Performs arithmetic safely (no `eval`) |
| `save_note` | Stores a note in PostgreSQL |
| `list_notes` | Reads saved notes from PostgreSQL |

Every request, the tools used, the response and the time are saved in an execution history table.

## Architecture

```
Browser --HTTPS (443)--> Nginx --127.0.0.1:8000--> Flask app --> PostgreSQL (127.0.0.1:5432)
                                                       |
                                                       +--HTTPS--> Gemini API (LLM)
```

- **Cloud:** AWS EC2 (t3.micro, 2 vCPU, 2 GB RAM, 20 GB gp3), Ubuntu Server LTS
- **Network:** VPC `10.0.0.0/16`, public subnet `10.0.0.0/20`, private subnet `10.0.128.0/20` (reserved)
- **Web server:** Nginx reverse proxy with a self-signed HTTPS certificate
- **Application:** Python / Flask, run as a systemd service under a restricted system user (`aiapp`)
- **Database:** PostgreSQL (`aidb`), with a limited user (`aiuser`) that can only read and insert
- **LLM:** Google Gemini API

## Repository contents

| File / folder | Purpose |
| --- | --- |
| `requirements.txt` | Python dependencies |
| `schema.sql` | Database tables (`notes`, `history`) |
| `ai-agent.service` | systemd service file |
| `nginx-ai-agent` | Nginx site configuration |
| `env.example` | Template for environment variables (no real secrets) |
| `static/` | Web interface files |

## Security

- Security group: port 22 (my IP only), 80 and 443 (public). Ports 8000 and 5432 are **not** exposed to the internet.
- UFW firewall allows only OpenSSH, 80 and 443.
- Nginx to app and app to database use loopback (`127.0.0.1`) only.
- Secrets are stored in a `.env` file readable only by root and passed to the app by systemd. **The `.env` file is not included in this repository.**
- The application runs as `aiapp`, a system account with no login shell.
- Web login is protected by `APP_PASSWORD`.

## Setup

### 1. Install packages

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y nginx python3-venv python3-pip postgresql unzip
```

### 2. Create users

```bash
sudo adduser devuser
sudo usermod -aG sudo devuser
sudo adduser --system --group aiapp
```

### 3. Install the application

```bash
git clone https://github.com/MariamSawera/ai-agent-sna.git
sudo cp -r ai-agent-sna /opt/ai-agent
cd /opt/ai-agent
sudo python3 -m venv venv
sudo venv/bin/pip install -r requirements.txt
```

### 4. Set up the database

```bash
sudo -u postgres psql
CREATE USER aiuser WITH PASSWORD 'choose_a_password';
CREATE DATABASE aidb;
\q

sudo -u postgres psql -d aidb < /opt/ai-agent/schema.sql
```

### 5. Configure environment variables

```bash
cd /opt/ai-agent
sudo cp env.example .env
sudo nano .env     # add your Gemini API key, database password and APP_PASSWORD
```

### 6. Run as a service

```bash
sudo cp ai-agent.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now ai-agent
```

### 7. Configure Nginx with HTTPS

```bash
sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/ssl/private/ai-agent.key -out /etc/ssl/certs/ai-agent.crt -subj "/CN=ai-agent"

sudo cp nginx-ai-agent /etc/nginx/sites-available/ai-agent
sudo ln -s /etc/nginx/sites-available/ai-agent /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

### 8. Enable the firewall

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

## Usage

Open `https://<PUBLIC_IP>` in a browser. It will warn about the self-signed certificate; choose to continue. Log in with any username and the `APP_PASSWORD`, then try instructions such as:

- `What is 245 * 18 + 90?`
- `Save a note: submit report`
- `Show my notes`

You can also call the API directly: `POST /api/agent`.

## Useful administration commands

| Command | Purpose |
| --- | --- |
| `top` | Processes and CPU usage |
| `free -h` | Memory usage |
| `df -h` | Disk usage |
| `sudo ss -tulpn` | Listening ports |
| `systemctl status nginx` | Nginx status |
| `sudo systemctl status ai-agent` | Application status |
| `sudo journalctl -u ai-agent -n 30` | Application logs |

## Database tables

| Table | Columns |
| --- | --- |
| `notes` | id, content, created_at |
| `history` | id, request, tools, response, created_at |
