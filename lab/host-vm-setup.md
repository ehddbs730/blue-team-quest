# 랩 호스트 VM 구성 (VMware + Ubuntu 24.04)

랩 구조: Windows → VMware Workstation → **Ubuntu 24.04 VM (랩 호스트)** → Vagrant + KVM → target / attacker

이 문서는 랩 호스트 VM을 만드는 순서다. 비밀번호 같은 값은 여기에 적지 않는다.

---

## 1. 준비
- [ ] Ubuntu 24.04 Desktop ISO를 ubuntu.com에서 직접 받기
- [ ] Windows에서 Hyper-V 계열 기능을 켜지 않기 (WSL, Docker Desktop, 코어 격리의 "메모리 무결성")
  - 켜지면 VMware 중첩 가상화가 안 되거나 매우 느려진다.
  - 확인: PowerShell `(Get-CimInstance Win32_ComputerSystem).HypervisorPresent` 가 `False`

## 2. VMware에서 VM 만들기
New Virtual Machine → **Custom**

| 항목 | 값 | 이유 |
|---|---|---|
| 설치 미디어 | 받은 ISO | |
| Guest OS | Linux / Ubuntu 64-bit | |
| 이름 | `ubuntu-lab` | |
| Processors | 1 processor × **6 cores** | target, attacker, 이후 SIEM까지 돌림 |
| Memory | **16 GB** (가능하면 20 GB) | SIEM이 RAM을 많이 씀 |
| Network | **NAT** | Bridged는 VM이 집/학교 네트워크에 직접 붙음 → 쓰지 않음 |
| Disk | **100 GB**, SCSI 기본값 | 박스 이미지, 로그가 쌓임 |

## 3. 처음 켜기 전에 (중요)
VM Settings에서:
- [ ] Processors → **Virtualize Intel VT-x/EPT or AMD-V/RVI** 체크 ← 이게 없으면 안에서 VM이 안 뜬다
- [ ] Display → 화면이 검게 나오거나 끊기면 **Accelerate 3D graphics** 끄기
- [ ] Options → Shared Folders → **Disabled** (호스트 파일과 섞이지 않게)
- [ ] 필요 없는 장치(프린터, 사운드) 제거
- [ ] NAT 설정에 포트 포워딩을 추가하지 않기 (Edit → Virtual Network Editor)

## 4. Ubuntu 설치
- [ ] 언어: 한국어 또는 English (터미널 오류 검색은 English가 편함)
- [ ] 설치 유형: 기본 설치, "디스크를 지우고 설치" (가상 디스크만 지워짐, Windows와 무관)
- [ ] 디스크 암호화(LVM 암호화): 사용 안 함 (랩 용도, 스냅샷 관리 단순화)
- [ ] 시간대: Seoul
- [ ] 사용자 계정: 강한 비밀번호. GitHub나 이 문서에 적지 않는다

## 5. 설치 직후
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y open-vm-tools-desktop git curl
sudo reboot
```
- [ ] 재부팅 후 창 크기 자동 조절, 클립보드 복사가 되면 VMware Tools 정상

## 6. 중첩 가상화 확인
```bash
egrep -c '(svm|vmx)' /proc/cpuinfo
```
- 0보다 큰 숫자 → 정상
- 0 → VM을 끄고 3번의 "Virtualize ... AMD-V/RVI" 설정을 다시 확인

## 7. GitHub 연결 (VM 안)
```bash
git config --global user.name "ehddbs730"
git config --global user.email "<GitHub 계정 이메일>"
sudo apt install -y gh
gh auth login        # GitHub.com → HTTPS → 브라우저 로그인
git clone https://github.com/ehddbs730/blue-team-quest.git ~/blue-team-quest
```

## 8. 스냅샷
| 시점 | 이름 예 |
|---|---|
| 5번 끝난 뒤 | `01-clean-install` |
| KVM + Vagrant 설치 후 | `02-vagrant-ready` |
| 공격 실습 전마다 | `xx-before-attack` |

---

## 자주 막히는 지점
- **안에서 VM이 안 뜸 / `/dev/kvm` 없음** → 3번 중첩 가상화 설정, 1번 Hyper-V 꺼짐 확인
- **화면이 검게 나오거나 매우 느림** → 3D 가속 끄기
- **`gh auth login` 브라우저가 안 열림** → 터미널에 나온 코드와 주소로 직접 로그인
- **디스크 부족** → VM 끄고 Settings → Hard Disk → Expand 후 Ubuntu에서 파티션 확장
