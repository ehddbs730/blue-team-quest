"""Blue Team Quest 공격 대상 웹앱 (학습용, 격리된 랩에서만 실행)

VULN_MODE=1 이면 취약 모드, 0 이면 안전 모드.
지금 단계: 로그인 + 게시판 + 요청 로그. 취약점은 다음 단계에서 추가.
"""
import json
import os
import sqlite3
import time
from functools import wraps

from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ----- 설정 (환경 변수로 바꿈) -----
VULN_MODE = os.environ.get("VULN_MODE", "0") == "1"
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "app.db"))
LOG_PATH = os.environ.get("LOG_PATH", os.path.join(BASE_DIR, "logs", "app.log"))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)  # 키를 코드에 적지 않음


# ----- DB -----
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row  # row["컬럼명"]으로 접근
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with app.app_context():
        with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
            get_db().executescript(f.read())


# ----- 로그: 한 줄에 JSON 하나 (SIEM에서 그대로 수집) -----
def write_log(event, **fields):
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "event": event,
        "ip": request.remote_addr,
        "method": request.method,
        "path": request.path,
        "user": session.get("username"),
        "ua": request.headers.get("User-Agent", ""),
        "vuln_mode": VULN_MODE,
        **fields,
    }
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


@app.after_request
def log_request(response):
    if not request.path.startswith("/static"):
        write_log("request", status=response.status_code, query=request.query_string.decode())
    return response


# ----- 로그인 필요한 페이지 표시 -----
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_mode():
    return {"vuln_mode": VULN_MODE}


# ----- 회원가입 / 로그인 -----
@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            error = "아이디와 비밀번호를 입력하세요."
        else:
            try:
                get_db().execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                get_db().commit()
                write_log("register", target_user=username)
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                error = "이미 있는 아이디입니다."
    return render_template("register.html", error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            write_log("login_success", target_user=username)
            return redirect(url_for("board"))
        write_log("login_failure", target_user=username)
        error = "아이디 또는 비밀번호가 틀렸습니다."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ----- 게시판 -----
@app.route("/")
def index():
    return redirect(url_for("board"))


@app.route("/board")
@login_required
def board():
    posts = get_db().execute(
        "SELECT p.id, p.title, p.created_at, u.username FROM posts p "
        "JOIN users u ON p.author_id = u.id ORDER BY p.id DESC"
    ).fetchall()
    return render_template("board.html", posts=posts)


@app.route("/board/new", methods=["GET", "POST"])
@login_required
def new_post():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "")
        if title:
            cur = get_db().execute(
                "INSERT INTO posts (title, body, author_id) VALUES (?, ?, ?)",
                (title, body, session["user_id"]),
            )
            get_db().commit()
            write_log("post_create", post_id=cur.lastrowid)
            return redirect(url_for("post", post_id=cur.lastrowid))
    return render_template("new_post.html")


@app.route("/board/<int:post_id>")
@login_required
def post(post_id):
    row = get_db().execute(
        "SELECT p.*, u.username FROM posts p JOIN users u ON p.author_id = u.id WHERE p.id = ?",
        (post_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return render_template("post.html", post=row)


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    # 기본은 127.0.0.1(자기 자신만). target VM에서는 HOST=0.0.0.0 으로 실행해 격리망에서 접속.
    # 취약 모드는 랩 밖에서 실행하지 않는다.
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")))
