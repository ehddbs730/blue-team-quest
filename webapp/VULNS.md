# 취약점 목록

> 학습용으로 일부러 넣은 취약점이다. 격리된 랩(target VM)에서만 실행하고 인터넷에 열지 않는다.
> `VULN_MODE=1` 취약 모드, `VULN_MODE=0`(기본) 안전 모드. 코드 위치는 `app.py`의 `[V1]`~`[V5]` 주석.

| # | 취약점 | 위치 | 플래그가 있는 곳 |
|---|---|---|---|
| V1 | 약한 로그인 (무차별 대입 무제한) | `POST /login` | 관리자 로그인 후 `/admin` 페이지 |
| V2 | SQL 인젝션 | `GET /board?q=` (제목 검색) | `secrets` 테이블 |
| V3 | 저장형 XSS | `POST /board/new` → `GET /board/<id>` | 관리자 쿠키 `bq_flag` |
| V4 | 디렉터리 노출 | `GET /files/` | `/files/backup/` 안의 백업 파일 |
| V5 | 파일 업로드 (확장자 검사 없음) | `POST /board/new` 첨부 | 허용 안 된 확장자 업로드 성공 시 화면 메시지 |

---

## V1. 약한 로그인

- **취약 모드:** 로그인 실패 횟수 제한 없음 → 단어 목록으로 관리자 비밀번호 대입 가능
- **공격 방법:** 랩 실행 시 `ADMIN_PASSWORD`를 단어 목록에 있는 약한 값으로 설정 → attacker VM에서 `/login`에 비밀번호를 반복 대입
- **남는 로그:** 같은 `ip`, 같은 `target_user`로 `login_failure`가 짧은 시간에 연속 → 마지막에 `login_success`
- **고치는 법 (안전 모드):** 같은 아이디로 5분 안에 5번 틀리면 잠금, `429` 응답 + `login_locked` 로그

## V2. SQL 인젝션

- **취약 모드:** 검색어를 SQL 문자열에 그대로 이어 붙임
  ```python
  sql = base + f"WHERE p.title LIKE '%{q}%' ORDER BY p.id DESC"
  ```
- **공격 방법:** `'`로 문자열을 닫고 `UNION SELECT`로 화면에 안 나오는 `secrets` 테이블 조회. DB 오류 메시지가 화면에 나와 구조 추측에 도움이 됨
- **남는 로그:** `search` 이벤트의 `q`에 `'`, `UNION`, `SELECT`, `--` / 문법이 틀린 시도는 `sql_error`
- **고치는 법 (안전 모드):** `?` 파라미터 바인딩으로 값만 전달, 오류는 일반 메시지로

## V3. 저장형 XSS

- **취약 모드:** 게시글 본문을 이스케이프 없이 출력(`{{ post.body|safe }}`) + 관리자 플래그 쿠키에 `HttpOnly` 없음
- **공격 방법:** 본문에 `<script>`를 넣은 글 작성 → 관리자가 글을 열면 스크립트가 `document.cookie`를 읽어 attacker VM으로 전송
- **남는 로그:** `post_create`의 `body_preview`에 `<script>` / attacker VM 쪽 수신 기록
- **고치는 법 (안전 모드):** Jinja 기본 이스케이프로 출력, 쿠키 `HttpOnly`

## V4. 디렉터리 노출

- **취약 모드:** `/files/` 폴더를 요청하면 파일 목록을 보여 줌. 웹 경로 안에 백업 파일(`backup/db_backup_old.txt`)이 있음
- **공격 방법:** `/files/` → `backup/` 발견 → 백업 파일 열람
- **남는 로그:** `dir_list` 이벤트, 이어서 `backup/` 경로의 `file_download`
- **고치는 법 (안전 모드):** 목록 기능 없음(404), 게시글 첨부로 등록된 파일만 내려받기 허용. 근본적으로는 백업 파일을 웹 경로에 두지 않음

## V5. 파일 업로드

- **취약 모드:** 확장자 검사 없이 원래 이름 그대로 저장, 내려받을 때 파일 종류대로 브라우저에서 열림 → `.html`을 올리면 스크립트가 같은 사이트에서 실행됨
- **공격 방법:** 첨부로 `evil.html` 업로드 → 플래그 메시지 확인 → `/files/evil.html` 접속 시 스크립트 실행
- **남는 로그:** `upload` 이벤트의 `ext`, `allowed: false`
- **고치는 법 (안전 모드):** 허용 확장자(`png, jpg, jpeg, gif, txt, pdf`)만, 이름은 랜덤(`uuid`)으로 저장, 항상 다운로드(`as_attachment`)로 제공
- **참고:** 이 플래그는 "검증 없이 올라갔다"는 확인용으로 서버가 직접 보여 준다. 실제 피해는 `.html` 실행(V3와 같은 결과)으로 확인

---

## 두 모드 비교 결과 (랩: attacker VM → target VM, 2026-12-16)

attacker(`10.10.10.20`)에서 target(`10.10.10.10`)을 상대로 `attack/verify.sh` 실행.
각 모드 전에 target의 DB·업로드 초기화 후 측정.

| # | 취약 모드 | 안전 모드 |
|---|---|---|
| V1 | `admin/sunshine → 302` 로그인 성공, `/admin` 플래그 획득 | `admin/sunshine → 429` 잠김, 플래그 없음 |
| V2 | `UNION SELECT`로 `secrets` 플래그 조회 | 결과 없음 |
| V4 | `/files/`에 `backup` 노출, 백업 파일 플래그 획득 | 목록·백업 파일 모두 없음 |
| V5 | `/files/evil.html → 200` (업로드·실행 성공) | `/files/evil.html → 404` (거부) |

- V3(저장형 XSS)은 피해자 브라우저가 필요해 랩 호스트 브라우저로 별도 확인 (예정).
- `verify.sh` 첫 버전은 V5를 `Content-Type`으로 판정했는데, 404 오류 페이지도 `text/html`이라
  구분되지 않았다. 상태 코드(200/404)로 바꿔 해결.
