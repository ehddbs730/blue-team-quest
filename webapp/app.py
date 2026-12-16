"""Blue Team Quest 공격 대상 웹앱 (학습용, 격리된 랩에서만 실행)

VULN_MODE=1 이면 취약 모드, 0(기본) 이면 안전 모드.
취약점 5개: 약한 로그인 / SQL 인젝션 / 저장형 XSS / 디렉터리 노출 / 파일 업로드
각 취약점 위치는 [V1]~[V5] 주석으로 표시. 상세 목록은 VULNS.md.
"""
import json
import mimetypes
import os
import secrets
import sqlite3
import time
import uuid
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import safe_join

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ----- 설정 (환경 변수로 바꿈) -----
VULN_MODE = os.environ.get("VULN_MODE", "0") == "1"
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "app.db"))
LOG_PATH = os.environ.get("LOG_PATH", os.path.join(BASE_DIR, "logs", "app.log"))
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))

ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "txt", "pdf"}
MAX_FAILS = 5          # 안전 모드: 이 횟수만큼 틀리면
LOCK_SECONDS = 300     # 이 시간(초) 동안 로그인 잠금

# ----- 플래그 (공격 성공 증거, 학습용 문자열) -----
FLAGS = {
    "login":  "FLAG{weak_login_no_rate_limit}",
    "sqli":   "FLAG{sqli_union_select_secrets}",
    "xss":    "FLAG{stored_xss_cookie_stolen}",
    "dir":    "FLAG{directory_listing_backup_found}",
    "upload": "FLAG{upload_without_ext_check}",
}

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)  # 키를 코드에 적지 않음
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024               # 업로드 최대 5MB

failed_logins = {}  # 안전 모드 로그인 잠금용: {아이디: [실패 시각, ...]}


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
    """테이블 생성 + 관리자 계정, 플래그, 백업 파일 심기"""
    with app.app_context():
        db = get_db()
        with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())

        # 관리자 비밀번호는 코드에 적지 않고 환경 변수로 받음 (없으면 랜덤)
        admin_pw = os.environ.get("ADMIN_PASSWORD")
        if not admin_pw:
            admin_pw = secrets.token_urlsafe(12)
            print(f"[init] ADMIN_PASSWORD 미설정 → 랜덤 생성: {admin_pw}", flush=True)
        db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                   ("admin", generate_password_hash(admin_pw)))
        db.execute("INSERT INTO secrets (name, value) VALUES (?, ?)", ("sqli_flag", FLAGS["sqli"]))
        db.commit()

        # [V4] 웹에서 접근 가능한 폴더 안에 백업 파일을 둠
        backup_dir = os.path.join(UPLOAD_DIR, "backup")
        os.makedirs(backup_dir, exist_ok=True)
        with open(os.path.join(backup_dir, "db_backup_old.txt"), "w", encoding="utf-8") as f:
            f.write(f"old backup\n{FLAGS['dir']}\n")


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
    write_log("request", status=response.status_code, query=request.query_string.decode())
    return response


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


# ----- 회원가입 -----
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
                get_db().execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                                 (username, generate_password_hash(password)))
                get_db().commit()
                write_log("register", target_user=username)
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                error = "이미 있는 아이디입니다."
    return render_template("register.html", error=error)


# ----- [V1] 약한 로그인 -----
def is_locked(username):
    """최근 LOCK_SECONDS 안에 MAX_FAILS번 이상 틀렸으면 잠금"""
    now = time.time()
    recent = [t for t in failed_logins.get(username, []) if now - t < LOCK_SECONDS]
    failed_logins[username] = recent
    return len(recent) >= MAX_FAILS


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        # 취약: 횟수 제한 없음 → 무차별 대입 가능 / 안전: 잠금
        if not VULN_MODE and is_locked(username):
            write_log("login_locked", target_user=username)
            return render_template("login.html", error="로그인 시도가 너무 많습니다. 잠시 후 다시 시도하세요."), 429

        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            failed_logins.pop(username, None)
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            write_log("login_success", target_user=username)
            resp = redirect(url_for("board"))
            if username == "admin":
                # [V3] 취약: JavaScript로 읽을 수 있는 쿠키(HttpOnly 꺼짐) / 안전: HttpOnly
                resp.set_cookie("bq_flag", FLAGS["xss"], httponly=not VULN_MODE, samesite="Lax")
            return resp

        failed_logins.setdefault(username, []).append(time.time())
        write_log("login_failure", target_user=username)
        error = "아이디 또는 비밀번호가 틀렸습니다."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    resp = redirect(url_for("login"))
    resp.delete_cookie("bq_flag")
    return resp


@app.route("/admin")
@login_required
def admin():
    if session.get("username") != "admin":
        abort(403)
    return render_template("admin.html", flag=FLAGS["login"])


# ----- 게시판 + [V2] SQL 인젝션 (검색) -----
@app.route("/")
def index():
    return redirect(url_for("board"))


@app.route("/board")
@login_required
def board():
    q = request.args.get("q", "")
    db = get_db()
    error = None
    base = ("SELECT p.id, p.title, p.created_at, u.username FROM posts p "
            "JOIN users u ON p.author_id = u.id ")
    try:
        if VULN_MODE:
            # 취약: 입력을 SQL 문자열에 그대로 이어 붙임 → ' UNION SELECT ... 가능
            sql = base + f"WHERE p.title LIKE '%{q}%' ORDER BY p.id DESC"
            posts = db.execute(sql).fetchall()
        else:
            # 안전: ? 자리에 값으로만 전달 (SQL 문법으로 해석되지 않음)
            sql = base + "WHERE p.title LIKE ? ORDER BY p.id DESC"
            posts = db.execute(sql, (f"%{q}%",)).fetchall()
    except sqlite3.Error as e:
        posts = []
        write_log("sql_error", q=q, error=str(e))
        # 취약: DB 오류 내용을 화면에 노출 / 안전: 일반 메시지
        error = f"DB 오류: {e}" if VULN_MODE else "검색 중 오류가 발생했습니다."
    if q:
        write_log("search", q=q, result_count=len(posts))
    return render_template("board.html", posts=posts, q=q, error=error)


# ----- 글쓰기 + [V5] 파일 업로드 -----
def save_upload(file):
    """저장한 파일 이름을 돌려줌. 안전 모드에서 거부하면 None"""
    original = os.path.basename(file.filename)  # 경로(../)는 두 모드 모두 제거
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    allowed = ext in ALLOWED_EXT
    write_log("upload", filename=original, ext=ext, allowed=allowed)

    if VULN_MODE:
        # 취약: 확장자 검사 없음, 원래 이름 그대로 저장 (.html 등도 올라감)
        stored = original
        if not allowed:
            flash(f"업로드 검증 우회 성공: {FLAGS['upload']}")
    else:
        # 안전: 허용 목록만, 이름은 랜덤으로 바꿔 저장
        if not allowed:
            flash("허용되지 않는 파일 형식입니다.")
            return None
        stored = f"{uuid.uuid4().hex}.{ext}"

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file.save(os.path.join(UPLOAD_DIR, stored))
    return stored


@app.route("/board/new", methods=["GET", "POST"])
@login_required
def new_post():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "")
        file = request.files.get("attachment")
        attachment = None
        if file and file.filename:
            attachment = save_upload(file)
            if attachment is None:
                return render_template("new_post.html")
        if title:
            cur = get_db().execute(
                "INSERT INTO posts (title, body, attachment, author_id) VALUES (?, ?, ?, ?)",
                (title, body, attachment, session["user_id"]))
            get_db().commit()
            # 본문 앞부분을 남겨 XSS 흔적을 로그에서 볼 수 있게 함
            write_log("post_create", post_id=cur.lastrowid, title=title,
                      body_preview=body[:200], attachment=attachment)
            return redirect(url_for("post", post_id=cur.lastrowid))
    return render_template("new_post.html")


@app.route("/board/<int:post_id>")
@login_required
def post(post_id):
    row = get_db().execute(
        "SELECT p.*, u.username FROM posts p JOIN users u ON p.author_id = u.id WHERE p.id = ?",
        (post_id,)).fetchone()
    if row is None:
        abort(404)
    # [V3] 저장형 XSS: 템플릿(post.html)에서 취약 모드일 때만 본문을 이스케이프 없이 출력
    return render_template("post.html", post=row)


# ----- [V4] 디렉터리 노출 + 첨부 파일 내려받기 -----
@app.route("/files/", defaults={"subpath": ""})
@app.route("/files/<path:subpath>")
def files(subpath):
    full = safe_join(UPLOAD_DIR, subpath)  # uploads 밖으로 나가는 경로는 None
    if full is None or not os.path.exists(full):
        abort(404)

    if VULN_MODE:
        if os.path.isdir(full):
            # 취약: 폴더 내용을 목록으로 보여 줌 → backup/ 같은 숨은 파일 발견
            write_log("dir_list", subpath=subpath)
            entries = sorted(os.listdir(full))
            return render_template("listing.html", subpath=subpath, entries=entries,
                                   is_dir=lambda n: os.path.isdir(os.path.join(full, n)))
        # 취약: 파일 종류대로 브라우저에서 바로 열림 → 올린 .html의 스크립트가 실행됨
        write_log("file_download", subpath=subpath)
        return send_file(full, mimetype=mimetypes.guess_type(full)[0] or "application/octet-stream")

    # 안전: 목록 없음, 게시글에 첨부로 등록된 파일만, 항상 다운로드로 제공
    registered = get_db().execute("SELECT 1 FROM posts WHERE attachment = ?", (subpath,)).fetchone()
    if os.path.isdir(full) or registered is None:
        abort(404)
    write_log("file_download", subpath=subpath)
    return send_file(full, as_attachment=True)


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    # 기본은 127.0.0.1(자기 자신만). target VM에서는 HOST=0.0.0.0 으로 실행해 격리망에서 접속.
    # 취약 모드는 랩 밖에서 실행하지 않는다.
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")))
