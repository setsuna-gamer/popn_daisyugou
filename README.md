# pop'n music 14 All-in-One ISO Builder

**English** | [日本語](README.ja.md) | [한국어](README.ko.md)

Python tools that take pop'n music 14 FEVER! (PS2, SLPM-66742) as a base and add songs, characters and backgrounds from the other home releases of pop'n music, producing a single "all-in-one" ISO for PCSX2.

> [!IMPORTANT]
> **Use at your own risk. No support is provided, so please do not send inquiries about problems.** This unofficial fan project has no connection whatsoever with Konami or Sony Interactive Entertainment. No game ISOs, executables, audio or images are included; you need images dumped from games you own. Read the [Disclaimer](#disclaimer) before use.

> **Tested only in the PCSX2 emulator. Real PS2 hardware is not recommended or supported.** Builds need 128 MB of RAM by default, but a retail PS2 has 32 MB and its RAM cannot be expanded. See [Known limitations](#known-limitations).

## Features

- **968 songs** with every supported source (full build of 2026-12-01)
- **Any combination of games**: duplicate songs are detected, and the version from the higher-quality source is kept
- **Categories by game** (1-3 to 20), plus TV ANIME, CS, BEMANI and more
- **Characters and backgrounds** converted to pop'n 14's format. PS1 and PSP characters keep the animations of their original games, and three characters (from pop'n 8 and portable 2) play as movies during their songs as in the originals
- **Character select** organized by the version each costume debuted in: green filters by version, yellow switches to other costumes of the same character. Costumes that no song uses (Mary, the KING and others) are selectable too, and costumes that differ only in their portrait are listed separately under the game that portrait is from
- **R-RANDOM** (shifts the lanes while keeping their order) added to the option screen
- **Hi-speed in 0.1 steps** (x1.0 to x10.0), with the actual value shown during play
- **Arcade charts** restored for songs from portable / portable 2 where available
- **Everything unlocked** by default (EX charts, ee'MALL, hidden songs)
- **Previews with key sounds**, mixed for games that have no preview audio
- **In-game mod menu**: auto hi-speed, SUDDEN+, LIFT, ROOF, FAST/SLOW, quick retry, autosave after each song and more (Japanese or English)
- **ISO or HostFS folder**: instead of a disc image, you can output a folder that PCSX2 boots directly
- **Separate save data**: the original pop'n 14 save folder is not touched

## Supported sources

Only pop'n music 14 is required. Everything else is optional.

| Game | Platform | Option |
|---|---|---|
| pop'n music 14 FEVER! | PS2 | 1st positional argument (**required**) |
| pop'n music 13 / 12 / 11 / 10 / 9 / 8 / 7 | PS2 | `--iso13` … `--iso7` |
| pop'n music BEST HITS! | PS2 | `--isobh` |
| pop'n music portable 2 | PSP | `--isopmp2` |
| pop'n music portable 2 DLC | PSP | `--dlcpmp2` (directory containing the `POPDLxxx` folders) |
| pop'n music portable | PSP | `--isopmp` |
| pop'n music 6 / 5 / 4 / 3 / 2 / 1 | PS1 | `--iso6` … `--iso1` |
| pop'n music Animation Melody | PS1 | `--isoanim` |
| pop'n music Disney Tunes | PS1 | `--isodisney` |

- Images may be 2048-byte-sector ISOs or raw 2352-byte-sector BINs. Other formats such as CHD and CSO are not supported.
- **Also supply `--iso9`** when you use 8, 7, BEST HITS!, or any PS1 or PSP game. Its characters and backgrounds are used as stand-ins.

## Requirements

- **Windows, macOS or Linux**. Development and testing are done on Windows; the macOS and Linux packages are built by GitHub Actions and have been tested less.
- **Python 3** (developed on 3.14) with NumPy, Pillow, SciPy and PyAV (on macOS and Linux, also `cryptography` for `--dlcpmp2`). Not needed if you use a [package](#packages-windows--macos--linux).
- **Fonts**: Japanese and Latin fonts installed on the system, or copied into a `fonts` folder next to `tools` (or next to the program in a package). [Alternative fonts](#fonts) can be used.
- **PCSX2** with the 128 MB RAM mode (real PS2 hardware is not supported)
- **Disk space**: about 13.5 GB for a full ISO (about 11 GB for a HostFS folder), plus the cache
- **Internet access** for banners and category logos that are not available locally

```powershell
python -m pip install numpy pillow scipy av
```

On macOS and Linux, also run `python3 -m pip install cryptography` if you use `--dlcpmp2`. The exact versions used for the packages are in [requirements-release.txt](requirements-release.txt).

### Fonts

The first font found is used: the default, then the alternatives in the order listed. Fonts are looked up by file name in the `fonts` folder first, then in the system font folders (Windows; macOS `~/Library/Fonts`, `/Library/Fonts`, `/System/Library/Fonts`; Linux `~/.local/share/fonts`, `~/.fonts`, `/usr/local/share/fonts`, `/usr/share/fonts`, including subfolders). After the Windows fonts in the table, these are tried: Hiragino Sans W6 (macOS), Noto Sans CJK / Noto Sans JP Bold (Linux: the `fonts-noto-cjk` package or similar), and Arial, Georgia, Liberation or DejaVu for Latin text. If none is found, the build stops and lists the fonts it looked for. To use another font, change the listed constant to its path (from the source code only; with a package, copy the font into the `fonts` folder instead).

| Used for | Default font | Constant | Suggested alternatives |
|---|---|---|---|
| Song titles and artists | `HGSoeiKakugothicUB_X0213(04).ttc` | `FONT` in [tools/genrefont.py](tools/genrefont.py) | `YuGothB.ttc`, `meiryob.ttc`, `BIZ-UDGothicB.ttc`, `msgothic.ttc` |
| Genre names | `NotoSansJP-VF.ttf` | `NOTO` in the same file | `YuGothB.ttc`, `BIZ-UDGothicB.ttc`. If the file does not exist, `FONT` is used. |
| Mod menu | `BIZ-UDGothicB.ttc` | `FONT` in [tools/modmenu.py](tools/modmenu.py) | `YuGothB.ttc`, `meiryob.ttc`, `msgothic.ttc` |
| FAST/SLOW | `ariblk.ttf` | `FS_FONT` in the same file | `arialbd.ttf` |
| Kanji in song comments that the game lacks | `BIZ-UDGothicB.ttc` | `FONT` in [tools/fontext.py](tools/fontext.py) | `YuGothB.ttc`, `meiryob.ttc`, `NotoSansJP-VF.ttf` |
| "CS" and "TV / ANIME" logos on character select | `georgiab.ttf` | Path in `cs_emblem()` in [tools/categories.py](tools/categories.py) | `timesbd.ttf` |

For example, to use Yu Gothic for song titles, change [tools/genrefont.py](tools/genrefont.py) as follows:

```python
FONT = r'C:\Windows\Fonts\YuGothB.ttc'
```

- The suggested fonts come with Japanese Windows. On other language editions, add **Japanese Supplemental Fonts** in Windows optional features, or install a free font such as [Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP) or [BIZ UDGothic](https://fonts.google.com/specimen/BIZ+UDGothic).
- You can point to a `.ttf`, `.otf` or `.ttc` file anywhere. Except for FAST/SLOW and the CS and TV / ANIME logos, it must contain Japanese characters, or they will appear as boxes.
- Text size and position vary slightly with the font. Rebuild after changing fonts.
- Nameplates and category badges pick an available font automatically.

## Building

### Packages (Windows / macOS / Linux)

The [releases page](https://github.com/setsuna-gamer/popn_daisyugou/releases) has packages that run without Python: Windows (x86-64, `.zip`), macOS (Intel, `.tar.gz`; also runs on Apple silicon through Rosetta 2) and Linux (x86-64, `.tar.gz`; needs glibc 2.35 or later, such as Ubuntu 22.04, Debian 12, Fedora 36 or RHEL 10 and later. On older systems, run from source). They are built by GitHub Actions ([.github/workflows/release.yml](.github/workflows/release.yml)) when a version tag is pushed. Extract one, open a terminal in the extracted folder, and write `.\popn_daisyugou.exe` (Windows) or `./popn_daisyugou` (macOS / Linux) instead of `python -u tools/proto_stage3.py` in the commands below. The `build`, `assets`, `categoryimage` and `fonts` folders next to the program are used. They contain no game data, banner images or decryption keys.

On macOS, if the program is blocked because it is from an unidentified developer, run `xattr -dr com.apple.quarantine <extracted folder>` once.

### From source

Run from the repository root. First create the output folder:

```powershell
New-Item -ItemType Directory -Force build
```

Build with a few games:

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_mod.iso --iso13 "D:/ISO/popn13.iso" --iso12 "D:/ISO/popn12.iso" --iso9 "D:/ISO/popn9.iso"
```

Build with everything:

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

Conversion results are cached in `build/cache/`, so the first build takes longer than later ones. Close PCSX2 before rebuilding, because an ISO that is open cannot be overwritten. If the output file already exists, it is updated in place.

### HostFS folder output

Give a folder as the output path and add `--hostfs` to write a folder for PCSX2's HostFS instead of an ISO. The other arguments are the same.

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_hostfs --hostfs --iso13 "D:/ISO/popn13.iso"
```

Rebuilding into the same folder rewrites only changed files and removes files that are no longer needed. See [Booting with HostFS](#booting-with-hostfs).

### DLC decryption keys

Only the DLC (`--dlcpmp2`) needs decryption keys. **The keys are not included in this repository**, and how to obtain them is not covered. Without them, omit `--dlcpmp2`; everything else, including portable 2 itself, still builds.

1. Save your own keys as `build/pgd_keys.local.json`. Each `<HEX>` is a 16-byte key written as 32 hexadecimal digits.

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

2. Add `--dlcpmp2` and build as usual. To keep the file elsewhere, set its path first:

```powershell
$env:POPN_PGD_KEYS = "D:/keys/pgd_keys.local.json"
```

If a key is missing or malformed, or does not match the data, the build stops with an error. `build/` and `*.local.json` are excluded from Git. Do not publish or share the keys.

### Other options

| Option | Effect |
|---|---|
| `--hostfs` | Write a HostFS folder instead of an ISO |
| `--locked` | Keep pop'n 14's original unlock conditions |
| `--ram32` | Stay within the PS2's real 32 MB of RAM (not for full builds) |
| `--official-banners` | Use only the banners in the source games |
| `--remy-banners` | Fetch banners from RemyWiki, ignoring local ones |

By default, banners are taken from `assets/banners*`, then the web (mainly RemyWiki), then the game itself. From RemyWiki, only a page whose song title and genre name both match is used (licensed songs listed by title are matched by title only); if there is none, the in-game image or text is used instead. Run `python tools/proto_stage3.py -h` for all options, including those for testing.

## Playing in PCSX2

1. Enable the 128 MB RAM (dev console) setting in PCSX2. In `PCSX2.ini`:
   ```ini
   [EmuCore/CPU]
   ExtraMemory = true
   ```
2. Boot the generated ISO from scratch. Do not load a save state made with a different build.

Saves go to the `BISLPM-66742popnmx` folder on the memory card. Their size depends on the number of songs, so do not expect saves to carry over between builds with different songs.

### Booting with HostFS

1. In addition to the 128 MB RAM setting above, turn on "Enable Host Filesystem" in PCSX2. In `PCSX2.ini`:
   ```ini
   [EmuCore]
   HostFs = true
   ```
2. Without inserting a disc, boot `popn14.elf` in the output folder.
   ```powershell
   & "C:\Program Files\PCSX2\pcsx2-qt.exe" -elf "D:\popn14_hostfs\popn14.elf"
   ```

PCSX2 treats this as a different game from the ISO version, so per-game settings made for the ISO do not carry over. Memory card saves go to the same folder as the ISO version. Booting, song select, play and results have been checked in PCSX2.

### Mod menu

Press pop'n buttons **2+4+6** together on music select. The menu is in Japanese by default and can be switched to English.

| Button | Action |
|---|---|
| Green | Move between items |
| Blue / Yellow | Change the value in small / large steps |
| Red, or 2+4+6 | Close |

| Item (menu order) | Range |
|---|---|
| Hi-speed mode | Option-screen value / auto (main BPM, MAX BPM, MIN BPM) |
| Auto hi-speed target (BPM × multiplier) | 100 to 2000 |
| SUDDEN+ (toggle with SELECT during play) | OFF, -200 to +90 |
| LIFT | -200 to 0 |
| ROOF | 0 to 340 |
| FAST/SLOW display | OFF / GREAT and below / including COOL |
| Quick retry | ON / OFF |
| Autosave after each song | ON / OFF |
| Key beam length, lane brightness | 0 to 100% |
| Timing adjustment | ±240 ms in 1 ms steps |
| Score formula | pop'n 14 / current (GREAT 0.7, GOOD 0.4) |
| COOL window | ±25 ms (judged to the millisecond) / pop'n 14 standard (±16 ms) |
| 言語 / Language | 日本語 / English |

- **Mod menu language**: change the last item, "言語 / Language".
- **Yellow buttons on music select**: in the Level and Name lists, each tap jumps to the next (previous) level or initial letter. Holding makes the original larger jumps (5 levels / kana row); press both to switch charts.
- **Hi-speed**: on the option screen, left/right blue changes hi-speed in 0.1 steps (x1.0 to x10.0, wrapping around). Hold to repeat. The original OFF (actually x1.2) is gone.
- **LIFT**: notes, judgment text, combo, FAST/SLOW, bombs and key beams move together with the judgment line.
- **FAST/SLOW**: when the display is on, the counts for the song also appear at the bottom right of the result screen.
- **R-RANDOM**: the random setting on the option screen cycles OFF → RANDOM → R-RANDOM → MIRROR → S-RANDOM (the other button goes backwards). R-RANDOM keeps the order of the lanes, as is or mirrored, and shifts them sideways by a random amount for each song (lanes that go past the edge wrap around; 5-button charts rotate within their 5 lanes; the original layout itself never comes up). Not available in battle play. The result screen and other places still show RANDOM.
- **Autosave after each song**: saves behind the result screen, if the game's own autosave is also on.
- **Quick retry**: hold one of 1/3/5/7/9 and one of 2/4/6/8, then press START during play. On the result screen, hold the same two kinds of buttons to go back to the option screen (only in modes that have an option screen before the song; not in ENJOY mode).

### Character select

| Button | Action |
|---|---|
| Green | Change the version shown (ALL, 20 to 1, CS, TV / ANIME) |
| Left / right yellow | Switch to the previous / next version's costume or color of the same character |

- The version is the game in which the costume first appeared. Costumes that debuted in songs new to the home releases are under "CS".
- In each list (ALL, each version, CS), a character's costumes are shown as one icon with the newest costume; use the yellow buttons for the others. Licensed costumes are not grouped.
- The usual Mimi and Nyami come first, followed by each game's own character select order (except for games without order data).
- The green arrows on screen show the buttons that change the version; they light up and a sound plays when pressed. Changing the version moves the cursor to that version's Mimi.
- Costumes for licensed songs are under "TV / ANIME". They are separate characters, even if the name is the same.

## Known limitations

- It has been tested only in PCSX2. Real hardware is not recommended or supported: default builds need PCSX2's 128 MB RAM mode, while a retail PS2 has 32 MB that cannot be expanded. `--ram32` builds fit in 32 MB, but leave no room for games older than pop'n 10 and have not been tested on real hardware. HostFS output is for PCSX2 as well.
- Some recent changes still await in-game checks; see [AGENTS.md](AGENTS.md).
- The saved default character depends on the set of characters. After a build that adds or removes any, select it again.
- A few songs have some missing key sounds.
- pop'n 14 has no hold notes, so Disney Tunes hold notes become ordinary notes at their start position.

## Repository layout

| Path | Contents |
|---|---|
| [tools/proto_stage3.py](tools/proto_stage3.py) | Main build script |
| `tools/popn*.py`, `tools/songs*.py` | Loaders and song lists for each game |
| [tools/modmenu.py](tools/modmenu.py) | Mod menu and gameplay patches |
| [tools/hslabel.py](tools/hslabel.py) | Images of the hi-speed values |
| [tools/fontext.py](tools/fontext.py) | Extra kanji for song comments |
| [tools/charver.py](tools/charver.py) | Costume debuts and character select order |
| `tools/charbuild.py`, `tools/ps1*.py`, `tools/psplayer.py` | Conversion of PS1 and PSP characters and backgrounds |
| [tools/hostfs.py](tools/hostfs.py) | HostFS folder output |
| `tools/analysis/` | Analysis helpers (`disasm.py` also needs `capstone`) |
| `assets/` | Arcade chart data for portable / portable 2 |
| [AGENTS.md](AGENTS.md) | Development guide and status (Japanese) |
| [REPORT.md](REPORT.md) | Technical details and reverse-engineering notes (Japanese) |
| [popn14-summary.md](popn14-summary.md) | Notes on earlier pop'n 14 patches (Japanese) |

## Credits

- [empress-megamix](https://github.com/marysiamzawka/empress-megamix): reference for the overall approach and the HostFS method
- [RemyWiki](https://remywiki.com/): song information and banners
- Japanese Wikipedia's list of pop'n music characters: reference for character debuts
- pop-toriaezu.com: arcade chart data
- libkirk / kirk-engine: reference for the PGD decryption

## Disclaimer

By using this project, you agree to the following.

- **Own risk, no warranty**: the software is provided as is, without warranty of any kind. To the extent permitted by law, the authors are not liable for any damage arising from its use, including data loss, corrupted saves or hardware and software failures.
- **No support**: please do not contact the authors about problems, setup or requests. Do not contact the companies below, or the PCSX2, RemyWiki, pop-toriaezu.com or Wikipedia operators, about this project either.
- **No affiliation**: this project has no connection whatsoever with Konami or Sony Interactive Entertainment, including their affiliates, and is not authorized, sponsored or endorsed by them.
- **Your own games only**: use only images you dumped yourself from games you legitimately own. Do not ask for or share game images, BIOS files, DLC or download links.
- **No redistribution or sale**: do not distribute, upload or sell generated ISOs or extracted game data, and do not use them commercially. They are for personal use only.
- **Follow the law and terms**: rules on dumping, modifying and decrypting games differ by country. Checking and following the applicable laws, licenses and website terms is your responsibility.
- **Make backups**: back up original images, memory cards and other important data before use.
- **Streaming and videos**: before publishing footage or audio, check the rights holders' guidelines yourself.
- **Changes**: specifications may change, and publication may end, without notice.
- **Rights**: pop'n music, PlayStation, PSP and all other names, trademarks, music and images belong to their respective owners, and are mentioned for identification only.

## License

The source code and documentation of this project are released under the **GNU General Public License v3.0 or later** (GPL-3.0-or-later). You may use, modify and redistribute them, including commercially, under its terms. When distributing them, keep the same license, the license text and copyright notices, mark your changes, and provide the source code. See [LICENSE](LICENSE).

The license does not cover game data, generated ISOs, trademarks, or third-party material such as the arcade chart data in `assets/`. Nothing in the disclaimer restricts the rights granted by the GPL for this project's code.
