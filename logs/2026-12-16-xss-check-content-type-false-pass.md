# [2026-12-16] 업로드 취약점 검증을 Content-Type으로 판정해 안전 모드가 통과처럼 보임

## 상황
2주차, 취약 웹앱을 target VM에 올린 뒤 attacker VM에서 취약점 5개를 두 모드로 검증하던 중.
파일 업로드(V5)가 막혔는지 확인하려고 `/files/evil.html`의 응답을 봤다.

## AI에게 한 요청
- 사용한 AI: Claude (Claude Code 데스크톱 앱)
- 요청 요지: "attacker에서 취약점 5개를 자동으로 확인하는 스크립트를 만들어 줘."

AI가 만든 `verify.sh`의 V5 판정 부분:

```bash
curl -s -I -b "$JAR2" "$T/files/evil.html" | grep -i '^content-type'
```

## AI의 답과 틀린 지점
AI는 "응답 Content-Type이 `text/html`이면 .html이 업로드되어 실행 가능한 상태"라고 판정하게 했다.

틀린 지점: 파일이 없을 때 뜨는 **404 오류 페이지도 `Content-Type: text/html`** 이다.
그래서 업로드가 막혀도(파일 없음) 똑같이 `text/html`이 나와, 취약 모드와 안전 모드가 구분되지 않았다.
판정 기준으로 상태 코드(200/404)를 봐야 하는데 Content-Type을 봤다.

## 틀린 것을 알아차린 방법
안전 모드로 바꿔 다시 돌렸는데 V5만 여전히 `text/html`이 나왔다.

```
=== V5 파일 업로드 (.html) ===
  evil.html Content-Type: Content-Type: text/html; charset=utf-8
```

V1·V2·V4는 안전 모드에서 전부 막혔는데 V5만 취약 모드와 같은 결과라 이상했다.
`curl -I` 대신 상태 코드를 직접 찍어 보니 안전 모드는 404(오류 페이지), 취약 모드는 200(실제 파일)이었다.
오류 페이지와 실제 파일의 Content-Type이 같다는 걸 그때 확인했다.

## 원인 분석
- 직접 원인: 판정 기준을 잘못 골랐다. "파일이 열리는가"는 Content-Type이 아니라 상태 코드로 봐야 한다.
- AI가 틀린 이유: 정상 응답만 가정하고 404 같은 오류 응답도 HTML로 온다는 점을 빠뜨렸다.
- 추가 문제: 두 모드가 같은 DB·업로드 폴더를 공유해, 취약 모드에서 올린 `evil.html`이 안전 모드 측정에 남아 있었다. 각 모드 전에 초기화가 필요했다.

## 해결 과정
1. V5 판정을 상태 코드로 변경.
   ```bash
   code=$(curl -s -o /dev/null -w "%{http_code}" -b "$JAR2" "$T/files/evil.html")
   echo "  evil.html 접근 코드: $code  (취약=200 / 안전=404)"
   ```
2. 각 모드 측정 전에 target의 DB·업로드를 초기화.
   ```
   sudo rm -f /var/lib/bqweb/app.db
   sudo rm -rf /var/lib/bqweb/uploads/*
   sudo bq-mode vuln   # 또는 safe
   ```
3. 다시 실행 → 취약 모드 200, 안전 모드 404로 또렷하게 갈렸다.

## 배운 점
- "성공했는가"를 응답 본문 종류(Content-Type)로 판정하면 안 된다. 404 오류 페이지도 `text/html`이다.
  접근 가능 여부는 HTTP 상태 코드로 본다.
- 보안 테스트는 취약/안전 두 상태의 결과가 **서로 달라야** 의미가 있다. 두 모드가 같은 결과면 판정 기준부터 의심한다.
- 모드를 바꿔 가며 비교할 때는 이전 모드가 남긴 데이터(DB, 업로드 파일)를 초기화해야 공정한 비교가 된다.
