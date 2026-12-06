# pop'n music 14 전곡 통합 ISO 빌더

[English](README.md) | [日本語](README.ja.md) | **한국어**

PS2판 pop'n music 14 FEVER!(SLPM-66742)를 바탕으로 다른 가정용 pop'n music의 곡, 캐릭터, 배경을 추가하여 PCSX2용 통합 ISO 하나를 만드는 Python 도구입니다.

> [!IMPORTANT]
> **본인 책임하에 사용하세요. 문제가 발생해도 문의하지 마세요.** 비공식 팬 프로젝트이며 코나미 및 소니 인터랙티브 엔터테인먼트와 아무런 관련이 없습니다. 게임의 ISO, 실행 파일, 음원, 이미지는 들어 있지 않으며, 본인이 소유한 게임에서 추출한 이미지가 필요합니다. 사용하기 전에 [면책 조항](#면책-조항)을 읽어 주세요.

> **에뮬레이터인 PCSX2에서만 동작을 확인했습니다. PS2 실기에서의 사용은 권장하지 않으며 지원하지 않습니다.** 기본 빌드에는 128MB 메모리가 필요하지만, 시판 PS2 실기는 32MB이며 증설할 수 없습니다. 자세한 내용은 [알려진 제한 사항](#알려진-제한-사항)을 참고하세요.

## 특징

- 지원 작품을 모두 사용하면 **968곡**(2026-12-01 전체 빌드 기준)
- **작품 조합은 자유**: 중복 곡을 찾아 음질이 더 좋은 작품의 버전을 남깁니다
- **작품별 카테고리**(1-3~20)와 TV ANIME, CS, BEMANI 등을 추가
- **캐릭터와 배경**도 pop'n 14 형식으로 변환하며, PS1·PSP 캐릭터도 원래 게임의 애니메이션으로 움직입니다. 곡 중에 영상이 나오는 캐릭터(pop'n 8과 portable 2의 3명)는 원작과 같은 영상으로 나옵니다
- **캐릭터 선택**을 의상이 처음 등장한 버전별로 정리. 초록 버튼으로 버전을 고르고, 노란 버튼으로 같은 캐릭터의 다른 의상으로 바꿀 수 있습니다. 담당곡이 없는 의상(메리, 킹 등)도 고를 수 있으며, 일러스트만 다른 것도 그 그림이 나온 작품에 따로 들어갑니다
- **R-RANDOM**(레인 순서를 유지한 채 옆으로 밀기)을 옵션 화면에 추가
- **0.1 단위 하이스피드**(x1.0~x10.0). 플레이 화면에도 실제 값이 표시됩니다
- portable / portable 2의 곡은 데이터가 있는 경우 **아케이드 채보**로 복원
- 기본적으로 **모두 해금**(EX 채보, ee'MALL, 숨겨진 곡)
- 미리듣기 음원이 없는 작품에는 **키음이 포함된 미리듣기**를 생성
- **게임 내 mod 메뉴**: 자동 하이스피드, SUDDEN+, LIFT, ROOF, FAST/SLOW, 빠른 재시작, 곡마다 자동 저장 등(일본어·영어)
- **ISO 외에 HostFS용 폴더도 출력 가능**: 디스크 이미지를 만들지 않고 PCSX2에서 폴더로 부팅합니다
- **별도의 세이브 폴더**: 원래 pop'n 14의 세이브 데이터는 건드리지 않습니다

## 지원 작품

필수 작품은 pop'n music 14뿐이며, 나머지는 모두 선택 사항입니다.

| 작품 | 기종 | 옵션 |
|---|---|---|
| pop'n music 14 FEVER! | PS2 | 첫 번째 인자(**필수**) |
| pop'n music 13 / 12 / 11 / 10 / 9 / 8 / 7 | PS2 | `--iso13` ~ `--iso7` |
| pop'n music BEST HITS! | PS2 | `--isobh` |
| pop'n music portable 2 | PSP | `--isopmp2` |
| pop'n music portable 2 DLC | PSP | `--dlcpmp2`(`POPDLxxx` 폴더들이 들어 있는 디렉터리) |
| pop'n music portable | PSP | `--isopmp` |
| pop'n music 6 / 5 / 4 / 3 / 2 / 1 | PS1 | `--iso6` ~ `--iso1` |
| pop'n music 애니메이션 멜로디 | PS1 | `--isoanim` |
| pop'n music 디즈니 튠즈 | PS1 | `--isodisney` |

- 2048바이트 섹터 ISO와 2352바이트 섹터 BIN을 사용할 수 있습니다. CHD, CSO 등은 지원하지 않습니다.
- 8, 7, BEST HITS!, PS1 작품, PSP 작품을 사용할 때는 **`--iso9`도 지정하세요**. 9의 캐릭터와 배경을 대신 사용하는 경우가 있습니다.

## 필요한 것

- **Windows, macOS, Linux**. 개발과 동작 확인은 Windows에서 하고 있습니다. macOS, Linux용 패키지는 GitHub Actions로 만들며, Windows만큼 확인하지는 않았습니다.
- **Python 3**(개발 환경은 3.14)과 NumPy, Pillow, SciPy, PyAV(macOS, Linux에서 `--dlcpmp2`를 쓰면 `cryptography`도). [패키지](#패키지windows--macos--linux)를 사용하면 필요 없습니다.
- **글꼴**: 시스템에 설치된 일본어 및 영문 글꼴, 또는 `tools`와 같은 위치의 `fonts` 폴더(패키지에서는 프로그램과 같은 위치)에 넣은 글꼴. [대체 글꼴](#글꼴)도 사용할 수 있습니다.
- 128MB RAM 모드로 설정한 **PCSX2**(PS2 실기는 지원하지 않습니다)
- **디스크 여유 공간**: 전체 빌드 ISO 약 13.5GB(HostFS용 폴더는 약 11GB)와 캐시 공간
- **인터넷 연결**: 로컬에 없는 배너와 카테고리 로고를 가져올 때 사용합니다

```powershell
python -m pip install numpy pillow scipy av
```

macOS, Linux에서 `--dlcpmp2`를 쓰면 `python3 -m pip install cryptography`도 실행하세요. 패키지에 사용한 버전은 [requirements-release.txt](requirements-release.txt)에 있습니다.

### 글꼴

기본 글꼴, 대체 글꼴 순으로 처음 찾은 것을 사용합니다. 글꼴은 파일 이름으로 먼저 `fonts` 폴더, 다음으로 시스템 글꼴 폴더(Windows, macOS의 `~/Library/Fonts`, `/Library/Fonts`, `/System/Library/Fonts`, Linux의 `~/.local/share/fonts`, `~/.fonts`, `/usr/local/share/fonts`, `/usr/share/fonts`. 하위 폴더 포함)에서 찾습니다. 표의 Windows 글꼴 다음으로 히라기노 가쿠 고딕 W6(macOS), Noto Sans CJK / Noto Sans JP Bold(Linux. `fonts-noto-cjk` 패키지 등), 영문용 Arial, Georgia, Liberation, DejaVu를 시도합니다. 아무것도 찾지 못하면 찾은 글꼴 목록을 표시하고 빌드를 멈춥니다. 다른 글꼴을 쓰려면 표에 있는 상수를 그 경로로 바꾸세요(소스 코드에서 실행할 때만. 패키지에서는 바꿀 수 없으므로 `fonts` 폴더에 넣으세요).

| 용도 | 기본 글꼴 | 변경할 상수 | 대체 글꼴 예 |
|---|---|---|---|
| 곡명, 아티스트명 | `HGSoeiKakugothicUB_X0213(04).ttc` | [tools/genrefont.py](tools/genrefont.py)의 `FONT` | `YuGothB.ttc`, `meiryob.ttc`, `BIZ-UDGothicB.ttc`, `msgothic.ttc` |
| 장르명 | `NotoSansJP-VF.ttf` | 같은 파일의 `NOTO` | `YuGothB.ttc`, `BIZ-UDGothicB.ttc`. 파일이 없으면 `FONT`를 사용합니다. |
| mod 메뉴 | `BIZ-UDGothicB.ttc` | [tools/modmenu.py](tools/modmenu.py)의 `FONT` | `YuGothB.ttc`, `meiryob.ttc`, `msgothic.ttc` |
| FAST/SLOW | `ariblk.ttf` | 같은 파일의 `FS_FONT` | `arialbd.ttf` |
| 곡 코멘트 중 게임에 없는 한자 | `BIZ-UDGothicB.ttc` | [tools/fontext.py](tools/fontext.py)의 `FONT` | `YuGothB.ttc`, `meiryob.ttc`, `NotoSansJP-VF.ttf` |
| 캐릭터 선택의 'CS', 'TV / ANIME' 로고 | `georgiab.ttf` | [tools/categories.py](tools/categories.py)의 `cs_emblem()` 안의 경로 | `timesbd.ttf` |

예를 들어 곡명에 Yu Gothic을 사용하려면 [tools/genrefont.py](tools/genrefont.py)를 다음과 같이 바꿉니다.

```python
FONT = r'C:\Windows\Fonts\YuGothB.ttc'
```

- 예로 든 글꼴은 일본어판 Windows에 포함되어 있습니다. 다른 언어판에서는 Windows의 선택적 기능에서 **일본어 추가 글꼴**을 설치하거나, [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP), [BIZ UDGothic](https://fonts.google.com/specimen/BIZ+UDGothic) 같은 무료 글꼴을 설치하세요.
- `.ttf`, `.otf`, `.ttc` 파일을 어느 위치에서든 지정할 수 있습니다. FAST/SLOW용과 CS, TV / ANIME 로고용을 제외하고는 일본어 문자가 포함된 글꼴이어야 합니다. 없는 문자는 네모로 표시됩니다.
- 글자 크기와 위치는 글꼴에 따라 조금 달라집니다. 글꼴을 바꾼 뒤에는 다시 빌드하세요.
- 네임플레이트와 카테고리 배지의 글꼴은 사용 가능한 것이 자동으로 선택됩니다.

## 빌드

### 패키지(Windows / macOS / Linux)

[릴리스 페이지](https://github.com/setsuna-gamer/popn_daisyugou/releases)에 Python 없이 실행되는 패키지가 있습니다: Windows(x86-64, `.zip`), macOS(Intel, `.tar.gz`. Apple 실리콘에서도 Rosetta 2로 실행됩니다), Linux(x86-64, `.tar.gz`. glibc 2.35 이상이 필요하며 Ubuntu 22.04, Debian 12, Fedora 36, RHEL 10 이후 등. 오래된 시스템에서는 소스 코드에서 실행하세요). 버전 태그를 push하면 GitHub Actions([.github/workflows/release.yml](.github/workflows/release.yml))가 만듭니다. 압축을 푼 폴더에서 터미널을 열고, 아래 명령의 `python -u tools/proto_stage3.py`를 `.\popn_daisyugou.exe`(Windows) 또는 `./popn_daisyugou`(macOS, Linux)로 바꿔 실행하세요. 프로그램과 같은 위치의 `build`, `assets`, `categoryimage`, `fonts` 폴더를 사용합니다. 게임 데이터, 배너 이미지, 복호화 키는 들어 있지 않습니다.

macOS에서 '확인되지 않은 개발자'라는 이유로 실행이 막히면 `xattr -dr com.apple.quarantine <압축을 푼 폴더>`를 한 번 실행하세요.

### 소스 코드에서

저장소 루트에서 실행합니다. 먼저 출력 폴더를 만듭니다.

```powershell
New-Item -ItemType Directory -Force build
```

일부 작품만으로 빌드하는 예:

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_mod.iso --iso13 "D:/ISO/popn13.iso" --iso12 "D:/ISO/popn12.iso" --iso9 "D:/ISO/popn9.iso"
```

모든 작품으로 빌드하는 예:

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_mod.iso `
  --iso13 "D:/ISO/popn13.iso" --iso12 "D:/ISO/popn12.iso" --iso11 "D:/ISO/popn11.iso" `
  --iso10 "D:/ISO/popn10.iso" --iso9 "D:/ISO/popn9.iso" --iso8 "D:/ISO/popn8.iso" `
  --iso7 "D:/ISO/popn7.iso" --isobh "D:/ISO/popn_besthits.bin" `
  --isopmp2 "D:/ISO/popn_portable2.iso" --dlcpmp2 "D:/PSP/GAME/ULJM05959" `
  --isopmp "D:/ISO/popn_portable.iso" `
  --iso6 "D:/ISO/popn6.bin" --iso5 "D:/ISO/popn5.bin" --iso4 "D:/ISO/popn4.bin" `
  --iso3 "D:/ISO/popn3.bin" --iso2 "D:/ISO/popn2.bin" --iso1 "D:/ISO/popn1.bin" `
  --isoanim "D:/ISO/popn_anim.bin" --isodisney "D:/ISO/popn_disney.bin"
```

변환 결과는 `build/cache/`에 저장되므로 첫 빌드는 이후 빌드보다 오래 걸립니다. 열려 있는 ISO는 덮어쓸 수 없으니 다시 빌드하기 전에 PCSX2를 닫으세요. 출력 파일이 이미 있으면 그 파일을 직접 갱신합니다.

### HostFS용 폴더 출력

출력 경로를 폴더로 하고 `--hostfs`를 붙이면, ISO 대신 PCSX2의 HostFS로 부팅하는 폴더를 만듭니다. 나머지 인자는 같습니다.

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_hostfs --hostfs --iso13 "D:/ISO/popn13.iso"
```

같은 폴더에 다시 빌드하면 바뀐 파일만 다시 쓰고, 필요 없어진 파일은 지웁니다. 부팅 방법은 [HostFS로 부팅하기](#hostfs로-부팅하기)를 참고하세요.

### DLC 복호화 키

복호화 키는 DLC(`--dlcpmp2`)에만 필요합니다. **키는 이 저장소에 포함되어 있지 않으며**, 입수 방법도 안내하지 않습니다. 키가 없으면 `--dlcpmp2`를 생략하세요. portable 2 본편을 포함한 나머지 작품은 그대로 빌드할 수 있습니다.

1. 직접 준비한 키를 `build/pgd_keys.local.json`에 저장합니다. `<HEX>`에는 16바이트 키를 32자리 16진수로 적습니다.

```json
{
  "kirk_38": "<HEX>",
  "kirk_39": "<HEX>",
  "kirk_63": "<HEX>",
  "loc_1CD4": "<HEX>",
  "loc_1CE4": "<HEX>",
  "loc_1CF4": "<HEX>",
  "dnas_1A90": "<HEX>",
  "dnas_1AA0": "<HEX>"
}
```

2. `--dlcpmp2`를 붙여 평소처럼 빌드합니다. 키 파일을 다른 곳에 두려면 먼저 경로를 설정합니다.

```powershell
$env:POPN_PGD_KEYS = "D:/keys/pgd_keys.local.json"
```

키가 없거나 형식이 잘못되었거나 데이터와 맞지 않으면 오류를 표시하고 빌드를 중단합니다. `build/`와 `*.local.json`은 Git에서 제외됩니다. 키를 공개하거나 공유하지 마세요.

### 기타 옵션

| 옵션 | 내용 |
|---|---|
| `--hostfs` | ISO 대신 HostFS용 폴더를 출력 |
| `--locked` | pop'n 14 원래의 해금 조건을 유지 |
| `--ram32` | PS2 실기와 같은 32MB 메모리에 맞춤(전체 빌드에는 적합하지 않음) |
| `--official-banners` | 원본 게임에 들어 있는 배너만 사용 |
| `--remy-banners` | 로컬 배너를 무시하고 RemyWiki에서 가져옴 |

기본적으로 `assets/banners*`, 웹(주로 RemyWiki), 게임 데이터 순으로 배너를 찾습니다. RemyWiki에서는 곡명과 장르명이 모두 일치하는 페이지의 배너만 사용하고(곡명으로 목록에 나오는 판권곡은 곡명만 대조), 없으면 게임 내 이미지나 글자를 사용합니다. 테스트용을 포함한 전체 옵션은 `python tools/proto_stage3.py -h`로 확인할 수 있습니다.

## PCSX2에서 플레이하기

1. PCSX2에서 128MB RAM(개발기) 설정을 켭니다. `PCSX2.ini`에서는 다음과 같습니다.
   ```ini
   [EmuCore/CPU]
   ExtraMemory = true
   ```
2. 생성한 ISO를 처음부터 부팅합니다. 다른 빌드에서 만든 상태 저장(세이브 스테이트)은 불러오지 마세요.

세이브 데이터는 메모리 카드의 `BISLPM-66742popnmx` 폴더에 저장됩니다. 크기가 곡 수에 따라 달라지므로, 수록곡이 다른 빌드 사이에서는 세이브가 이어진다고 기대하지 마세요.

### HostFS로 부팅하기

1. 위의 128MB RAM 설정에 더해 PCSX2의 'Enable Host Filesystem'을 켭니다. `PCSX2.ini`에서는 다음과 같습니다.
   ```ini
   [EmuCore]
   HostFs = true
   ```
2. 디스크를 넣지 않고 출력 폴더의 `popn14.elf`를 부팅합니다.
   ```powershell
   & "C:\Program Files\PCSX2\pcsx2-qt.exe" -elf "D:\popn14_hostfs\popn14.elf"
   ```

PCSX2는 ISO판과 다른 게임으로 취급하므로, ISO판에 적용한 게임별 설정은 이어지지 않습니다. 메모리 카드의 저장 위치는 ISO판과 같습니다. 부팅, 선곡, 플레이, 결과 화면까지 PCSX2에서 확인했습니다.

### mod 메뉴

선곡 화면에서 팝픈 버튼 **2+4+6**을 동시에 누릅니다. 메뉴는 기본적으로 일본어이며 영어로 바꿀 수 있습니다.

| 버튼 | 동작 |
|---|---|
| 초록 | 항목 이동 |
| 파랑 / 노랑 | 값을 작게 / 크게 변경 |
| 빨강 또는 2+4+6 | 닫기 |

| 항목(메뉴 순서) | 범위 |
|---|---|
| 하이스피드 방식 | 옵션 화면의 값 / 자동(메인 BPM, MAX BPM, MIN BPM) |
| 자동 하이스피드 목표값(BPM×배율) | 100~2000 |
| SUDDEN+(플레이 중 SELECT로 전환) | OFF, -200~+90 |
| LIFT | -200~0 |
| ROOF | 0~340 |
| FAST/SLOW 표시 | OFF / GREAT 이하 / COOL 포함 |
| 빠른 재시작 | ON / OFF |
| 곡마다 자동 저장 | ON / OFF |
| 키 빔 길이, 레인 배경 밝기 | 0~100% |
| 타이밍 조정 | ±240ms(1ms 단위) |
| 점수 계산식 | 14 기본 / 현행(GREAT 0.7, GOOD 0.4) |
| COOL 판정 폭 | ±25ms(1ms 단위로 판정) / 14 표준(±16ms) |
| 言語 / Language | 日本語 / English |

- **mod 메뉴 언어**: 마지막 항목 "言語 / Language"에서 바꿉니다.
- **선곡 화면의 노란 버튼**: 레벨순·이름순에서는 한 번 누를 때마다 다음(이전) 레벨이나 머리글자로 이동합니다. 길게 누르면 원래대로 크게(레벨 5단위, 가나 행 단위) 이동하고, 좌우를 동시에 누르면 채보가 바뀝니다.
- **하이스피드**: 옵션 화면에서 좌우 파란 버튼을 누르면 0.1 단위로 바뀝니다(x1.0~x10.0, 10.0과 1.0은 이어짐). 길게 눌러도 됩니다. 원래의 OFF(실제로는 1.2배)는 없습니다.
- **LIFT**: 판정 라인과 함께 노트, 판정 문자, 콤보 수, FAST/SLOW, 봄, 키 빔이 움직입니다.
- **FAST/SLOW**: 표시를 켜면 결과 화면 오른쪽 아래에 그 곡의 횟수도 나옵니다.
- **R-RANDOM**: 옵션 화면의 랜덤 설정이 OFF → RANDOM → R-RANDOM → MIRROR → S-RANDOM 순으로 바뀝니다(반대쪽 버튼은 역순). R-RANDOM은 원래 순서 또는 좌우 반전(MIRROR)한 순서를 유지한 채 곡마다 무작위 칸만큼 옆으로 밉니다(끝을 넘은 레인은 반대쪽으로 돌아옴. 5버튼 채보는 5개 레인 안에서 돕니다. 원래 배치 그대로는 나오지 않습니다). 대전 플레이에서는 쓸 수 없습니다. 결과 화면 등의 표시는 RANDOM 그대로입니다.
- **곡마다 자동 저장**: 게임 자체의 자동 저장도 켜져 있을 때, 결과 화면 뒤에서 저장합니다.
- **빠른 재시작**: 플레이 중 1/3/5/7/9 중 하나와 2/4/6/8 중 하나를 누른 채 START를 누릅니다. 결과 화면에서는 같은 두 종류를 계속 누르면 옵션 화면으로 돌아갑니다(곡 전에 옵션 화면이 있는 모드만. ENJOY 모드는 불가).

### 캐릭터 선택

| 버튼 | 동작 |
|---|---|
| 초록 | 표시할 버전 변경(ALL, 20~1, CS, TV / ANIME) |
| 왼쪽 / 오른쪽 노랑 | 같은 캐릭터의 이전 / 다음 버전 의상이나 색으로 변경 |

- 버전은 그 의상이 처음 등장한 작품입니다. 가정용 신곡(CS 곡)에서 처음 나온 의상은 'CS'에 들어갑니다.
- 같은 목록(ALL, 각 버전, CS) 안에서는 같은 캐릭터의 의상을 아이콘 하나로 묶고 가장 새로운 의상을 표시합니다. 다른 의상은 노란 버튼으로 고릅니다. 판권곡 의상은 묶지 않습니다.
- 기본 미미와 냐미가 맨 앞에 오고, 그다음은 각 작품의 캐릭터 선택 순서입니다(순서 정보가 없는 작품 제외).
- 화면의 초록 화살표는 버전을 바꾸는 버튼의 안내입니다. 누르면 빛나고 소리가 납니다. 바꾸면 커서가 그 버전의 미미로 이동합니다.
- 판권곡 의상은 'TV / ANIME'에 들어갑니다. 이름이 같아도 별도의 캐릭터로 취급합니다.

## 알려진 제한 사항

- PCSX2에서만 동작을 확인했습니다. 실기에서의 사용은 권장하지 않으며 지원하지 않습니다. 기본 빌드에는 PCSX2의 128MB RAM 모드가 필요하고, 시판 PS2 실기는 32MB이며 증설할 수 없습니다. `--ram32`로 32MB에 맞춘 빌드도 만들 수 있지만, pop'n 10보다 이전 작품을 넣을 여유가 없고 실기에서는 확인하지 않았습니다. HostFS 출력도 PCSX2용입니다.
- 최근 변경 사항 중 일부는 아직 게임 내에서 확인하지 않았습니다. [AGENTS.md](AGENTS.md)를 참고하세요.
- 저장된 기본 캐릭터는 수록 캐릭터 구성에 따라 달라집니다. 구성이 달라진 빌드로 바꾸면 다시 선택하세요.
- 일부 키음을 찾지 못한 곡이 몇 곡 있습니다.
- pop'n 14에는 롱 노트가 없으므로, 디즈니 튠즈의 롱 노트는 시작 지점의 일반 노트로 바뀝니다.

## 파일 구성

| 경로 | 내용 |
|---|---|
| [tools/proto_stage3.py](tools/proto_stage3.py) | 메인 빌드 스크립트 |
| `tools/popn*.py`, `tools/songs*.py` | 작품별 로더와 곡 목록 |
| [tools/modmenu.py](tools/modmenu.py) | mod 메뉴와 플레이 기능 패치 |
| [tools/hslabel.py](tools/hslabel.py) | 하이스피드 값 이미지 |
| [tools/fontext.py](tools/fontext.py) | 곡 코멘트용 한자 추가 |
| [tools/charver.py](tools/charver.py) | 의상의 첫 등장과 캐릭터 선택 순서 |
| `tools/charbuild.py`, `tools/ps1*.py`, `tools/psplayer.py` | PS1·PSP 캐릭터와 배경 변환 |
| [tools/hostfs.py](tools/hostfs.py) | HostFS용 폴더 출력 |
| `tools/analysis/` | 분석 보조 도구(`disasm.py`에는 `capstone`도 필요) |
| `assets/` | portable / portable 2용 아케이드 채보 데이터 |
| [AGENTS.md](AGENTS.md) | 개발 안내와 현재 상황(일본어) |
| [REPORT.md](REPORT.md) | 기술 세부 사항과 분석 기록(일본어) |
| [popn14-summary.md](popn14-summary.md) | 이전 pop'n 14 패치 정리(일본어) |

## 감사의 말

- [empress-megamix](https://github.com/marysiamzawka/empress-megamix): 전체 방식과 HostFS 방식의 참고 자료
- [RemyWiki](https://remywiki.com/): 곡 정보와 배너
- 일본어판 위키백과의 pop'n music 등장 캐릭터 문서: 캐릭터 첫 등장 참고
- pop-toriaezu.com: 아케이드 채보 데이터
- libkirk / kirk-engine: PGD 복호화 처리 참고

## 면책 조항

이 프로젝트를 사용하면 다음 사항에 동의한 것으로 간주합니다.

- **본인 책임, 무보증**: 이 소프트웨어는 어떠한 보증도 없이 있는 그대로 제공됩니다. 법령이 허용하는 범위에서, 데이터 손실, 세이브 데이터 손상, 기기나 소프트웨어의 오류를 포함하여 사용으로 인해 발생한 손해에 대해 제작자는 책임지지 않습니다.
- **지원 없음**: 문제가 발생해도 제작자에게 문의하지 마세요. 설치 방법 질문이나 요청도 받지 않습니다. 아래 기업이나 PCSX2, RemyWiki, pop-toriaezu.com, 위키백과 운영자에게도 이 프로젝트에 관해 문의하지 마세요.
- **기업과 무관**: 이 프로젝트는 코나미 및 소니 인터랙티브 엔터테인먼트(각 관계사 포함)와 아무런 관련이 없으며, 허가, 후원, 승인을 받지 않았습니다.
- **본인의 게임만 사용**: 정당하게 소유한 게임에서 직접 추출한 이미지만 사용하세요. 게임 이미지, BIOS, DLC, 다운로드 링크를 요구하거나 공유하지 마세요.
- **재배포 및 판매 금지**: 생성한 ISO나 추출한 게임 데이터를 배포, 업로드, 판매하거나 상업적으로 이용하지 마세요. 개인적인 용도로만 사용하세요.
- **법령과 약관 준수**: 게임의 추출, 개조, 복호화에 관한 규정은 나라마다 다릅니다. 적용되는 법령, 사용권 계약, 웹사이트 약관을 확인하고 지킬 책임은 사용자에게 있습니다.
- **백업**: 사용하기 전에 원본 이미지, 메모리 카드 등 중요한 데이터를 백업하세요.
- **방송 및 영상 공개**: 영상이나 음원을 공개하기 전에 권리자의 가이드라인을 직접 확인하세요.
- **변경 및 공개 종료**: 예고 없이 사양을 변경하거나 공개를 종료할 수 있습니다.
- **권리 귀속**: pop'n music, PlayStation, PSP를 비롯한 명칭, 상표, 음악, 이미지의 권리는 각 권리자에게 있습니다. 이러한 명칭은 식별 목적으로만 사용합니다.

## 라이선스

이 프로젝트의 소스 코드와 문서는 **GNU General Public License v3.0 이상**(GPL-3.0-or-later)으로 공개합니다. 이 조건에 따라 상업적 이용을 포함하여 사용, 수정, 재배포할 수 있습니다. 배포할 때는 같은 라이선스를 적용하고, 라이선스 본문과 저작권 표시를 유지하고, 변경 사실을 밝히고, 소스 코드를 제공하세요. 자세한 내용은 [LICENSE](LICENSE)를 참고하세요.

게임 데이터, 생성한 ISO, 상표, `assets/`의 아케이드 채보 데이터 같은 제3자 자료는 이 라이선스의 대상이 아닙니다. 면책 조항은 이 프로젝트의 코드에 대해 GPL이 부여하는 권리를 제한하지 않습니다.
