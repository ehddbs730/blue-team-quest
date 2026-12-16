# lab: 실습 랩

공격 대상 서버(Ubuntu 24.04)와 공격용 환경을 외부와 분리해 구성한다.
목표: **명령 하나로 랩 전체를 다시 만들 수 있게 한다.**

## 구성

Windows → VMware Workstation(NAT) → Ubuntu 24.04 랩 호스트 → Vagrant + KVM(libvirt) → VM 2대

| VM | 역할 | OS | 네트워크 |
|---|---|---|---|
| target | 공격 대상 서버 | Ubuntu 24.04 | 격리망(`bluequest-lab`)만 |
| attacker | 공격용 환경 (nmap, curl) | Ubuntu 24.04 | 격리망(`bluequest-lab`)만 |

- 격리망은 libvirt `forward_mode none`: 외부로 나가는 경로 없음
- 구성도: [docs/lab-diagram.md](../docs/lab-diagram.md)
- 랩 호스트 VM 준비: [host-vm-setup.md](host-vm-setup.md)

## 사용법

랩 호스트(Ubuntu VM)의 `lab/` 폴더에서 실행한다.

```
vagrant up              # 랩 생성
vagrant status          # 상태 확인
vagrant ssh attacker    # 공격 VM 접속
vagrant destroy -f      # 랩 삭제
```

## 웹앱 (target VM)

`vagrant up` 때 `webapp/`이 target VM에 설치되고 `bqweb` 서비스로 실행된다.
격리망 IP의 80번 포트에만 열린다.

| 항목 | 위치 |
|---|---|
| 코드 | `/opt/bqweb` |
| 설정 (모드, 키) | `/etc/bqweb.env` (root만 읽기) |
| DB, 업로드 | `/var/lib/bqweb` |
| 앱 로그 (JSON) | `/var/log/bqweb/app.log` |

```
BQ_VULN_MODE=0 vagrant up target         # 처음부터 안전 모드로 (기본은 취약 모드)
BQ_ADMIN_PASSWORD=<약한 값> vagrant up target   # 무차별 대입 실습용 관리자 비밀번호
vagrant provision target                 # 코드만 다시 배포 (DB, 설정 유지)

# target VM 안에서
sudo bq-mode vuln | safe                 # 모드 전환 (서비스 재시작)
sudo journalctl -u bqweb                 # 서비스 로그 (랜덤 관리자 비밀번호도 여기 출력)
sudo tail -f /var/log/bqweb/app.log      # 앱 로그
```

## 도구 선택 이유

- **VMware Workstation**: PC에 이미 설치되어 있었고, 중첩 가상화(AMD-V)를 켤 수 있음
- **Ubuntu VM 안에서 Vagrant 실행**: Windows 환경을 건드리지 않고 랩을 VM 하나에 모아 둠. 문제가 생기면 스냅샷으로 되돌릴 수 있음
- **Vagrant**: `Vagrantfile` 하나로 VM 구성을 코드로 남기고, 명령 하나로 다시 만들 수 있음
- **KVM(libvirt)**: Linux 안에서 기본으로 쓰는 가상화라 중첩 환경에서 가볍게 동작함
- **박스 `cloud-image/ubuntu-24.04`**: libvirt용 Ubuntu 24.04 박스가 제공됨 (bento 최신 버전은 libvirt 미제공)
