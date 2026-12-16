# [2026-12-16] 랩 호스트 VM 부팅 시 중첩 가상화(AMD-V) 사용 불가

## 상황
2주차 시작, 웹앱을 만들기 위해 VMware에서 랩 호스트 VM(`ubuntu-lab`)을 켰다.
1주차에는 정상 부팅됐는데 이번에는 부팅 전에 아래 창이 떴다.

```
Virtualized AMD-V/RVI is not supported on this platform.
Continue without virtualized AMD-V/RVI?
```

이대로 `Yes`를 누르면 Ubuntu 안에서 KVM을 쓸 수 없어 `vagrant up`으로 target·attacker VM을 띄울 수 없다.

## AI에게 한 요청
- 사용한 AI: Claude (Claude Code 데스크톱 앱)
- 프롬프트 전문:

```
(오류 창 스크린샷 첨부) 근데 문제가 하나 생겼어. 우분투를 켜니 이 문제가 생겨
```

## AI의 답과 틀린 지점
AI는 Windows 상태를 조회한 뒤 다음과 같이 답했다.

- 창에서는 `No`를 눌러 KVM 없이 부팅하지 않기
- Windows 하이퍼바이저가 켜져 있고, 메모리 무결성(HVCI)이 켜져 있음
- Windows 보안 → 장치 보안 → 코어 격리 → 메모리 무결성 끄기 → 재부팅

틀린 지점: 진단과 해결 방법은 맞았다.
다만 "12/10~12/11 Windows 업데이트가 메모리 무결성을 다시 켰다"는 원인은 설치 기록을 보고 한 추정이고, 확인된 사실은 아니다.

## 틀린 것을 알아차린 방법
PowerShell로 Windows 상태를 조회했다.

```powershell
(Get-CimInstance Win32_ComputerSystem).HypervisorPresent
Get-CimInstance -ClassName Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard
```

| 항목 | 1주차 | 문제 발생 시 | 해결 후 |
|---|---|---|---|
| HypervisorPresent | False | True | False |
| 메모리 무결성(HVCI) | 꺼짐 | 켜짐 (실행 중) | 꺼짐 |

## 원인 분석
- 직접 원인: 메모리 무결성이 켜지면서 Windows가 Hyper-V 하이퍼바이저를 먼저 띄웠다.
  하이퍼바이저가 CPU 가상화 기능(AMD-V)을 차지하면 VMware가 VM 안으로 넘겨줄 수 없다.
- 켜진 계기: 12/10~12/11에 Windows 업데이트 3건이 설치된 기록이 있어 업데이트로 추정한다. 확인은 못 했다.

## 해결 과정
1. 오류 창에서 `No` 선택 (KVM 없이 부팅하지 않음)
2. Windows 보안 → 장치 보안 → 코어 격리 세부 정보 → 메모리 무결성 끔
3. 재부팅
4. 다시 조회 → `HypervisorPresent: False`, HVCI 꺼짐 확인
5. `ubuntu-lab` 정상 부팅

## 배운 점
- VMware에서 중첩 가상화를 쓰려면 Windows 하이퍼바이저가 꺼져 있어야 한다.
  메모리 무결성, Hyper-V, WSL2, Docker Desktop 등은 하이퍼바이저를 켠다.
- Windows 업데이트 뒤에는 보안 설정이 바뀌었을 수 있다.
  랩을 켜기 전에 `HypervisorPresent` 값부터 확인한다.
- 메모리 무결성을 끄면 커널 보호가 약해진다. 랩용 PC라서 감수한 선택이다.
