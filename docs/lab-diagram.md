# 랩 구성도 (1주차)

```mermaid
flowchart TB
    subgraph WIN["Windows 호스트 PC"]
        subgraph VMW["VMware Workstation (NAT)"]
            subgraph HOST["Ubuntu 24.04 랩 호스트<br/>Vagrant + KVM(libvirt)"]
                MGMT["관리망 (vagrant-libvirt NAT)<br/>VM → 바깥 방향만 허용"]
                subgraph LAB["격리망 bluequest-lab<br/>외부로 나가는 경로 없음"]
                    TGT["target<br/>Ubuntu 24.04<br/>공격 대상 서버"]
                    ATK["attacker<br/>Ubuntu 24.04<br/>nmap, curl"]
                end
            end
        end
    end

    ATK -- "공격 트래픽 (격리망 안에서만)" --> TGT
    TGT -.- MGMT
    ATK -.- MGMT
```

## 구성 요소

| 층 | 구성 | 역할 |
|---|---|---|
| 1 | Windows + VMware Workstation | 랩 전체를 담는 바깥 껍데기. VM은 NAT로만 연결 (Bridged 사용 안 함) |
| 2 | Ubuntu 24.04 랩 호스트 | Vagrant와 KVM으로 실습 VM을 만들고 관리 |
| 3 | target / attacker | 실습 VM. `vagrant up` 한 줄로 생성, `vagrant destroy`로 삭제 |

## 외부와 분리한 방법
- **격리망:** libvirt 네트워크를 `forward_mode: none`으로 만들어 바깥으로 나가는 경로를 없앴다. 공격 트래픽은 이 망 안에서만 오간다.
- **관리망:** vagrant-libvirt가 `vagrant ssh` 접속과 패키지 설치용으로 자동으로 붙인다. VM에서 바깥으로 나가는 것만 가능하고, 바깥에서 VM으로 들어오는 경로는 없다.
- **VMware NAT:** 랩 호스트도 집/학교 네트워크에 직접 붙지 않는다. 포트 포워딩도 설정하지 않았다.

## 분리 확인 (랩 호스트에서)
```bash
vagrant status                                    # target, attacker 모두 running
vagrant ssh attacker -c "ping -c 3 <target>"      # 격리망 안에서 통신됨
virsh -c qemu:///system net-dumpxml bluequest-lab # 출력에 <forward> 없음 = 격리망
```
