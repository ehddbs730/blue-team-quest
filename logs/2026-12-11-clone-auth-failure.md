# [2026-12-11] Private 저장소 clone 인증 실패

## 상황
1주차, 코드 저장소와 포트폴리오 저장소를 GitHub에 만든 뒤 개인 PC에 clone하려던 중.
Public 저장소(`ehddbs730.github.io`)는 clone됐는데 Private 저장소(`blue-team-quest`)만 실패했다.

## AI에게 한 요청
- 사용한 AI: Claude (Claude Code 데스크톱 앱)
- 프롬프트 전문:

```
https://github.com/ehddbs730/ehddbs730.github.io.git
https://github.com/ehddbs730/blue-team-quest.git
https 주소야
```

## AI의 답과 틀린 지점
AI는 저장소를 만들기 전에 이렇게 안내했다.

> 처음 push할 때는 브라우저 로그인 창이 뜨면 거기서 직접 로그인해 주세요.

그리고 인증 상태를 확인하지 않은 채 두 저장소를 바로 `git clone` 했다.

틀린 지점: 로그인 창은 뜨지 않았다. PC에 예전에 저장된 GitHub 자격 증명이 남아 있어서
Git이 그 값을 그대로 썼고, 그 값이 만료되어 바로 실패했다.
AI는 "저장된 자격 증명이 없는 깨끗한 PC"를 가정했다.

## 틀린 것을 알아차린 방법
clone 출력의 오류 메시지:

```
remote: Invalid username or token. Password authentication is not supported for Git operations.
fatal: Authentication failed for 'https://github.com/ehddbs730/blue-team-quest.git/'
```

- Public 저장소는 인증 없이 읽을 수 있어서 성공했다. 그래서 문제가 처음에 드러나지 않았다.
- Private 저장소는 인증이 필요해서 저장된 값이 쓰였고, 거기서 실패했다.
- 로그인 창 없이 바로 실패했다는 것이 "새로 묻지 않고 저장된 값을 썼다"는 근거다.

## 원인 분석
- 직접 원인: Windows 자격 증명 관리자에 남아 있던 `git:https://github.com` 항목이 만료됨.
- AI가 틀린 이유: 맥락 부족. AI는 이 PC에 예전 GitHub 로그인 기록이 있는지 몰랐고,
  확인하지 않고 일반적인 첫 사용 흐름을 안내했다.
- 내 질문의 문제: 이 PC에서 예전에 GitHub를 쓴 적이 있다는 정보를 주지 않았다.

## 해결 과정
1. 오류 메시지를 보고 Public / Private 차이를 확인 → 인증 문제로 범위를 좁힘.
2. Windows 검색 → "자격 증명 관리자" → Windows 자격 증명에서 `git:https://github.com` 항목 제거.
3. PowerShell에서 다시 clone:
   ```
   git clone https://github.com/ehddbs730/blue-team-quest.git
   ```
4. clone이 성공했고, 자격 증명 관리자에 `git:https://github.com` 항목이 새로 생성됨.
5. `git status`로 `main` 브랜치, `origin` 연결 정상 확인.

## 배운 점
- Public 저장소 접근 성공만으로 인증 상태가 정상이라고 판단할 수 없다.
  Private 저장소 접근이 실패하면 기존에 저장된 자격 증명의 유효성부터 확인해야 한다.
- `Invalid username or token`은 비밀번호 오타보다 저장된 자격 증명 만료를 먼저 의심한다.
- Git은 자격 증명 관리자(Git Credential Manager)에 저장된 값이 있으면 새로 묻지 않고 그 값을 쓴다.
  로그인 창이 뜨지 않고 바로 실패하면 저장된 값이 쓰였다는 신호다.
