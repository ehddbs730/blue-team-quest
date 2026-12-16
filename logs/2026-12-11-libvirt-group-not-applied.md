# [2026-12-11] KVM 설치 확인은 정상이었는데 libvirt 권한이 없었음

## 상황
1주차, VMware 안의 Ubuntu 24.04 랩 호스트에 KVM(libvirt)과 Vagrant를 설치한 뒤
설치가 제대로 됐는지 확인하던 중.

## AI에게 한 요청
- 사용한 AI: Claude (Claude Code 데스크톱 앱)
- 프롬프트 전문:

```
6으로 나오네
```
(중첩 가상화 확인 명령 `egrep -c '(svm|vmx)' /proc/cpuinfo` 결과를 알려 줌 → AI가 KVM, Vagrant 설치와 확인 명령을 안내)

```
(확인 명령 실행 결과 스크린샷 첨부) 문제 없는거야?
```

## AI의 답과 틀린 지점
AI는 설치 후 확인 명령으로 다음을 안내했다.

```bash
kvm-ok
virsh list --all
vagrant --version
vagrant plugin list
```

`virsh list --all`이 오류 없이 빈 표를 출력해서 정상처럼 보였다.

틀린 지점: `sudo` 없이 실행한 `virsh`는 **내 계정 전용 공간(`qemu:///session`)**에 접속한다.
그런데 vagrant-libvirt가 쓰는 곳은 **시스템 공간(`qemu:///system`)**이다.
그래서 이 확인 명령으로는 libvirt 그룹 권한이 없는 문제가 드러나지 않았다.

내 쪽 실수도 있었다. AI는 `usermod -aG libvirt,kvm $USER` 뒤에
"로그아웃 후 다시 로그인해야 적용된다"고 안내했지만, 나는 다시 로그인하지 않고 확인 명령을 실행했다.

## 틀린 것을 알아차린 방법
결과를 다시 검토한 AI가 시스템 공간에 직접 접속해 보라고 추가로 안내했다.

```
$ groups
ubuntu adm cdrom sudo dip plugdev users lpadmin

$ virsh -c qemu:///system list --all
error: failed to connect to the hypervisor
error: Failed to connect socket to '/var/run/libvirt/libvirt-sock': Permission denied
```

- `groups` 결과에 `libvirt`, `kvm`이 없었다.
- 시스템 공간 접속이 `Permission denied`로 실패했다.

## 원인 분석
- 직접 원인: 그룹 추가(`usermod`)는 새로 로그인한 세션부터 적용되는데, 재부팅이나 재로그인을 하지 않았다.
- AI가 틀린 이유: 검증 방법 부족. 확인 명령이 실제로 Vagrant가 쓰는 환경(`qemu:///system`)을 시험하지 않았다.
- 내 문제: 안내 중 "다시 로그인" 단계를 건너뛰었다.

## 해결 과정
1. `groups`로 현재 세션의 그룹 확인 → `libvirt`, `kvm` 없음
2. `virsh -c qemu:///system list --all` → `Permission denied`
3. `sudo reboot`로 재부팅
4. 다시 확인

```
$ groups
ubuntu adm cdrom sudo dip plugdev users lpadmin libvirt kvm

$ virsh -c qemu:///system list --all
 Id   Name   State
--------------------
```

그룹이 적용되고 시스템 공간 접속도 정상이 됐다.

## 배운 점
- 확인 명령은 "오류가 안 나는지"가 아니라 "실제로 쓸 환경을 시험하는지"를 봐야 한다.
  libvirt는 `qemu:///session`과 `qemu:///system`이 다르다.
- `usermod`로 그룹을 바꾸면 재로그인(또는 재부팅) 전까지 적용되지 않는다.
- 권한을 바꾼 뒤에는 `groups`(또는 `id`)로 현재 세션에 반영됐는지 먼저 확인하고 다음 단계로 넘어간다.
