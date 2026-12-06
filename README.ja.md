# pop'n music 14 全曲統合 ISO ビルダー

[English](README.md) | **日本語** | [한국어](README.ko.md)

PS2 版 pop'n music 14 FEVER!（SLPM-66742）をベースに、ほかの家庭用 pop'n music の曲・キャラクター・背景を追加し、PCSX2 用の「全部入り」ISO を 1 つ作る Python ツールです。

> [!IMPORTANT]
> **自己責任でご利用ください。問題が発生しても、お問い合わせはご遠慮ください。** 非公式のファンプロジェクトであり、コナミおよびソニー・インタラクティブエンタテインメントとは一切関係ありません。ゲームの ISO・実行ファイル・音声・画像は含まれておらず、自分で所有するゲームから吸い出したイメージが必要です。使用前に[免責事項](#免責事項)をお読みください。

> **動作確認はエミュレーターの PCSX2 だけで行っています。PS2 実機での使用は非推奨で、サポート対象外です。** 既定のビルドは 128MB のメモリが必要ですが、市販の PS2 実機は 32MB で、増設できません。詳しくは[既知の制限](#既知の制限)をお読みください。

## 特徴

- 対応作品をすべて使うと **968 曲**（2026-12-01 のフルビルド）
- **作品の組み合わせは自由**: 重複曲を検出し、音質の良い作品の版を残します
- **作品別カテゴリ**（1-3 〜 20）のほか、TV ANIME・CS・BEMANI などを追加
- **キャラクターと背景**も pop'n 14 の形式に変換。PS1・PSP のキャラクターも、元のゲームのアニメーションで動きます。曲中に映像が流れるキャラクター（pop'n 8 と portable 2 の 3 体）は、元と同じ映像になります
- **キャラクターセレクト**を衣装の初出バージョン順に整理。緑ボタンで絞り込み、黄ボタンで同じキャラクターの別衣装に切り替えられます。担当曲のない衣装（マリィ、キングなど）も選べ、立ち絵だけが違うものも、その絵の作品の枠に別に入ります
- **0.1 刻みのハイスピード**（x1.0〜x10.0）。プレイ画面にも実際の値を表示します
- **R-RANDOM**（レーンの並びを保ったまま、ずらす）をオプション画面に追加
- portable / portable 2 の曲は、データがあるものを **AC 譜面**に復元
- 既定で**すべて解禁**（EX 譜面・ee'MALL・隠し曲）
- プレビュー音声のない作品には、**キー音入りプレビュー**を生成
- **ゲーム内 mod メニュー**: 自動ハイスピード、SUDDEN+、LIFT、ROOF、FAST/SLOW、クイックリトライ、1 曲ごとのオートセーブなど（日本語・英語）
- **ISO のほかに HostFS 用フォルダも出力可能**: ディスクイメージを作らず、PCSX2 でフォルダから起動します
- **セーブデータは別フォルダ**: 元の pop'n 14 のセーブには触れません

## 対応作品

必須なのは pop'n music 14 だけです。ほかはすべて任意です。

| 作品 | 機種 | オプション |
|---|---|---|
| pop'n music 14 FEVER! | PS2 | 第 1 引数（**必須**） |
| pop'n music 13 / 12 / 11 / 10 / 9 / 8 / 7 | PS2 | `--iso13` 〜 `--iso7` |
| pop'n music BEST HITS! | PS2 | `--isobh` |
| pop'n music portable 2 | PSP | `--isopmp2` |
| pop'n music portable 2 の DLC | PSP | `--dlcpmp2`（`POPDLxxx` フォルダが入っているディレクトリ） |
| pop'n music portable | PSP | `--isopmp` |
| pop'n music 6 / 5 / 4 / 3 / 2 / 1 | PS1 | `--iso6` 〜 `--iso1` |
| pop'n music アニメーションメロディ | PS1 | `--isoanim` |
| pop'n music ディズニーチューンズ | PS1 | `--isodisney` |

- 使えるイメージは、2048 バイトセクタの ISO と 2352 バイトセクタの BIN です。CHD や CSO などには対応していません。
- 8・7・BEST HITS!・PS1 作品・PSP 作品を使う場合は、**`--iso9` も指定してください**。9 のキャラクターと背景を代役として使います。

## 必要なもの

- **Windows・macOS・Linux**。開発と動作確認は Windows で行っています。macOS・Linux 用のパッケージは GitHub Actions で作っており、確認は Windows ほど行っていません。
- **Python 3**（開発環境は 3.14）と NumPy・Pillow・SciPy・PyAV（macOS・Linux で `--dlcpmp2` を使う場合は `cryptography` も）。[パッケージ](#パッケージwindows--macos--linux)を使う場合は不要です。
- **フォント**: システムに入っている日本語・欧文フォント、または `tools` と同じ場所の `fonts` フォルダ（パッケージではプログラムと同じ場所）に置いたフォント。[代替フォント](#フォント)も使えます。
- 128MB RAM モードに設定した **PCSX2**（PS2 実機には対応していません）
- **空き容量**: 全作品入りの ISO で約 13.5GB（HostFS 用フォルダは約 11GB）と、キャッシュの分
- **インターネット接続**: 手元にないバナーとカテゴリロゴの取得に使います

```powershell
python -m pip install numpy pillow scipy av
```

macOS・Linux で `--dlcpmp2` を使う場合は `python3 -m pip install cryptography` も実行してください。パッケージに使った版は [requirements-release.txt](requirements-release.txt) にあります。

### フォント

既定のフォント、代替フォントの順に、最初に見つかったものを使います。フォントはファイル名で、まず `fonts` フォルダ、次にシステムのフォントフォルダ（Windows、macOS の `~/Library/Fonts`・`/Library/Fonts`・`/System/Library/Fonts`、Linux の `~/.local/share/fonts`・`~/.fonts`・`/usr/local/share/fonts`・`/usr/share/fonts`。サブフォルダも含む）から探します。表の Windows のフォントのあとに、ヒラギノ角ゴシック W6（macOS）、Noto Sans CJK / Noto Sans JP Bold（Linux。`fonts-noto-cjk` パッケージなど）、欧文用の Arial・Georgia・Liberation・DejaVu を試します。どれも見つからないときは、探したフォントを表示してビルドを止めます。ほかのフォントを使うときは、表の定数をそのパスに変更してください（ソースコードから使う場合だけ。パッケージでは変更できません。パッケージでは `fonts` フォルダに置いてください）。

| 用途 | 既定のフォント | 変更する定数 | 代替フォントの例 |
|---|---|---|---|
| 曲名・アーティスト名 | `HGSoeiKakugothicUB_X0213(04).ttc` | [tools/genrefont.py](tools/genrefont.py) の `FONT` | `YuGothB.ttc`、`meiryob.ttc`、`BIZ-UDGothicB.ttc`、`msgothic.ttc` |
| ジャンル名 | `NotoSansJP-VF.ttf` | 同じファイルの `NOTO` | `YuGothB.ttc`、`BIZ-UDGothicB.ttc`。ファイルがなければ `FONT` を使います。 |
| mod メニュー | `BIZ-UDGothicB.ttc` | [tools/modmenu.py](tools/modmenu.py) の `FONT` | `YuGothB.ttc`、`meiryob.ttc`、`msgothic.ttc` |
| FAST/SLOW | `ariblk.ttf` | 同じファイルの `FS_FONT` | `arialbd.ttf` |
| 曲コメントの、ゲームにない漢字 | `BIZ-UDGothicB.ttc` | [tools/fontext.py](tools/fontext.py) の `FONT` | `YuGothB.ttc`、`meiryob.ttc`、`NotoSansJP-VF.ttf` |
| キャラクターセレクトの「CS」「TV / ANIME」ロゴ | `georgiab.ttf` | [tools/categories.py](tools/categories.py) の `cs_emblem()` 内のパス | `timesbd.ttf` |

たとえば曲名に游ゴシックを使う場合は、[tools/genrefont.py](tools/genrefont.py) を次のように変更します。

```python
FONT = r'C:\Windows\Fonts\YuGothB.ttc'
```

- 例に挙げたフォントは、日本語版 Windows に付属しています。ほかの言語版では、Windows のオプション機能で**日本語補助フォント**を追加するか、[Noto Sans JP](https://fonts.google.com/noto/specimen/Noto+Sans+JP) や [BIZ UDGothic](https://fonts.google.com/specimen/BIZ+UDGothic) などの無料フォントを入れてください。
- `.ttf`・`.otf`・`.ttc` を、どの場所からでも指定できます。FAST/SLOW 用と CS・TV / ANIME ロゴ用以外は、日本語の文字が入っているフォントにしてください。入っていない文字は四角で表示されます。
- 文字の大きさや位置は、フォントによって少し変わります。変更後はビルドし直してください。
- ネームプレートとカテゴリバッジのフォントは、使えるものが自動で選ばれます。

## ビルド

### パッケージ（Windows / macOS / Linux）

[リリースページ](https://github.com/setsuna-gamer/popn_daisyugou/releases)に、Python なしで動くパッケージがあります: Windows（x86-64、`.zip`）、macOS（Intel、`.tar.gz`。Apple シリコンでも Rosetta 2 で動きます）、Linux（x86-64、`.tar.gz`。glibc 2.35 以上が必要で、Ubuntu 22.04・Debian 12・Fedora 36・RHEL 10 以降など。古いシステムではソースコードから実行してください）。版のタグを push すると GitHub Actions（[.github/workflows/release.yml](.github/workflows/release.yml)）が作ります。展開したフォルダでターミナルを開き、以下のコマンドの `python -u tools/proto_stage3.py` を `.\popn_daisyugou.exe`（Windows）または `./popn_daisyugou`（macOS・Linux）に置き換えて実行してください。プログラムと同じ場所の `build`・`assets`・`categoryimage`・`fonts` フォルダを使います。ゲームのデータ・バナー画像・復号鍵は含まれていません。

macOS で「開発元を確認できない」として止められたときは、`xattr -dr com.apple.quarantine <展開したフォルダ>` を一度実行してください。

### ソースコードから

リポジトリのルートで実行します。まず出力先フォルダを作ります。

```powershell
New-Item -ItemType Directory -Force build
```

一部の作品だけでビルドする例:

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_mod.iso --iso13 "D:/ISO/popn13.iso" --iso12 "D:/ISO/popn12.iso" --iso9 "D:/ISO/popn9.iso"
```

全作品でビルドする例:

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

変換結果は `build/cache/` に保存されるため、初回のビルドは 2 回目以降より時間がかかります。開いている ISO は上書きできないので、再ビルドの前に PCSX2 を閉じてください。出力ファイルがすでにある場合は、そのファイルを直接更新します。

### HostFS 用フォルダの出力

出力先をフォルダにして `--hostfs` を付けると、ISO の代わりに、PCSX2 の HostFS で起動するフォルダを書き出します。ほかの引数は同じです。

```powershell
python -u tools/proto_stage3.py "D:/ISO/popn14.iso" build/popn14_hostfs --hostfs --iso13 "D:/ISO/popn13.iso"
```

同じフォルダへ再ビルドすると、変わったファイルだけを書き換え、不要になったファイルは消します。起動方法は [HostFS で起動する](#hostfs-で起動する)を参照してください。

### DLC の復号鍵

復号鍵が必要なのは DLC（`--dlcpmp2`）だけです。**鍵はこのリポジトリに含まれていません。** 入手方法も案内しません。鍵がない場合は `--dlcpmp2` を省いてください。portable 2 本体を含め、ほかの作品はそのままビルドできます。

1. 自分で用意した鍵を `build/pgd_keys.local.json` に保存します。`<HEX>` には、16 バイトの鍵を 32 桁の 16 進数で書きます。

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

2. `--dlcpmp2` を付けて、通常どおりビルドします。鍵を別の場所に置く場合は、先にパスを設定します。

```powershell
$env:POPN_PGD_KEYS = "D:/keys/pgd_keys.local.json"
```

鍵が足りない場合、書式が違う場合、データと合わない場合は、エラーを表示してビルドが止まります。`build/` と `*.local.json` は Git の対象外です。鍵を公開・共有しないでください。

### その他のオプション

| オプション | 内容 |
|---|---|
| `--hostfs` | ISO の代わりに HostFS 用フォルダを出力する |
| `--locked` | pop'n 14 本来の解禁条件を残す |
| `--ram32` | PS2 実機と同じ 32MB のメモリに収める（全作品入りには不向き） |
| `--official-banners` | 元のゲームに入っているバナーだけを使う |
| `--remy-banners` | 手元のバナーを使わず、RemyWiki から取得する |

既定では、`assets/banners*`、Web（主に RemyWiki）、ゲーム内の順にバナーを探します。RemyWiki からは、曲名とジャンル名の両方が一致したページのバナーだけを使い（曲名で一覧に並ぶ版権曲は曲名だけで照合）、なければゲーム内の画像か文字になります。テスト用も含む全オプションは `python tools/proto_stage3.py -h` で確認できます。

## PCSX2 で遊ぶ

1. PCSX2 で 128MB RAM（開発機）の設定を有効にします。`PCSX2.ini` では次のとおりです。
   ```ini
   [EmuCore/CPU]
   ExtraMemory = true
   ```
2. 生成した ISO を最初から起動します。別のビルドで作ったステートセーブは読み込まないでください。

セーブデータは、メモリーカードの `BISLPM-66742popnmx` フォルダに保存されます。大きさが曲数によって変わるため、収録曲の違うビルドへの引き継ぎは期待しないでください。

### HostFS で起動する

1. 上の 128MB RAM の設定に加えて、PCSX2 の「Enable Host Filesystem」を有効にします。`PCSX2.ini` では次のとおりです。
   ```ini
   [EmuCore]
   HostFs = true
   ```
2. ディスクを入れずに、出力フォルダの `popn14.elf` を起動します。
   ```powershell
   & "C:\Program Files\PCSX2\pcsx2-qt.exe" -elf "D:\popn14_hostfs\popn14.elf"
   ```

PCSX2 は ISO 版とは別のゲームとして扱うので、ISO 版に付けたゲーム別の設定は引き継がれません。メモリーカードの保存先は ISO 版と同じです。起動・選曲・プレイ・リザルトまで PCSX2 で確認しています。

### mod メニュー

選曲画面で、ポップンボタンの **2+4+6** を同時に押します。メニューは既定で日本語です（英語に切り替えられます）。

| ボタン | 操作 |
|---|---|
| 緑 | 項目の移動 |
| 青 / 黄 | 値を小さく / 大きく増減 |
| 赤、または 2+4+6 | 閉じる |

| 項目（メニュー順） | 範囲 |
|---|---|
| ハイスピード | オプション画面の値 / 自動（メイン BPM・MAX BPM・MIN BPM） |
| 自動の目標値（BPM×倍率） | 100〜2000 |
| SUDDEN+（プレイ中に SELECT で着脱） | OFF、-200〜+90 |
| LIFT | -200〜0 |
| ROOF | 0〜340 |
| FAST/SLOW 表示 | OFF / GREAT 以下 / COOL 含む |
| クイックリトライ | ON / OFF |
| 1 曲ごとのオートセーブ | ON / OFF |
| キービームの長さ、レーン背景の明るさ | 0〜100% |
| タイミング調整 | ±240ms（1ms 刻み） |
| スコア計算式 | 14 標準 / 現行（GREAT 0.7・GOOD 0.4） |
| COOL 判定幅 | ±25ms（1ms 単位で判定）/ 14 標準（±16ms） |
| 言語 / Language | 日本語 / English |

- **mod メニューの言語**: 最後の項目「言語 / Language」で切り替えます。
- **選曲の黄ボタン**: レベル順・名前順では、黄ボタンを 1 回押すたびに次（前）のレベル・頭文字へ移動します。長押しは元のまま大きく（レベル 5 ごと・五十音の行ごとに）移動し、左右同時押しは譜面の切り替えです。
- **ハイスピード**: オプション画面で左右の青ボタンを押すと、0.1 刻みで変わります（x1.0〜x10.0、10.0 と 1.0 はつながる）。長押しにも対応しています。元の OFF（実際は 1.2 倍）はありません。
- **LIFT**: 判定ラインと一緒に、ノーツ・判定文字・コンボ数・FAST/SLOW・ボム・キービームが動きます。
- **FAST/SLOW**: 表示を ON にすると、リザルト画面の右下にその曲の回数も出ます。
- **R-RANDOM**: オプション画面のランダムの切り替えが OFF → RANDOM → R-RANDOM → MIRROR → S-RANDOM の順になります（逆送りは逆順）。R-RANDOM は元の並び、または左右反転（MIRROR）した並びを保ったまま、曲ごとにランダムな数だけ横にずらします（端は反対側へ回る。5 ボタン譜面は 5 レーンの中で回る。元の配置そのものにはならない）。対戦プレイでは使えません。リザルトなどの表示は RANDOM のままです。
- **1 曲ごとのオートセーブ**: ゲーム本体のオートセーブも ON のとき、リザルト画面の裏で保存します。
- **クイックリトライ**: プレイ中に 1/3/5/7/9 のどれかと 2/4/6/8 のどれかを押しながら、START を押します。リザルト画面では、同じ 2 種類を押し続けるとオプション画面に戻ります（曲の前にオプション画面があるモードだけ。ENJOY モードは不可）。

### キャラクターセレクト

| ボタン | 操作 |
|---|---|
| 緑 | 表示するバージョンを切り替える（ALL、20〜1、CS、TV / ANIME） |
| 左黄 / 右黄 | 同じキャラクターの、1 つ古い / 新しいバージョンの衣装や色に切り替える |

- バージョンは、その衣装が初めて登場した作品です。家庭用の新曲（CS 曲）が初出の衣装は「CS」に入ります。
- 同じ一覧（ALL・各バージョン・CS）の中では、同じキャラクターの衣装を 1 つのアイコンにまとめ、いちばん新しい衣装を表示します。ほかの衣装は黄ボタンで選びます。版権曲の衣装はまとめません。
- 並びは通常のミミ・ニャミが先頭で、その後は各作品のキャラクターセレクトの順です（順番の情報がない作品を除く）。
- 画面の緑の矢印は、バージョンを切り替えるボタンの案内です。押すと光り、音が鳴ります。切り替えると、カーソルはその枠のミミに移ります。
- 版権曲の衣装は「TV / ANIME」に入ります。同じ名前でも別のキャラクターとして扱います。

## 既知の制限

- 動作確認は PCSX2 だけで行っています。実機での使用は非推奨で、サポート対象外です。既定のビルドは PCSX2 の 128MB RAM モードが必要で、市販の PS2 実機は 32MB のまま増設できません。`--ram32` で 32MB に収めるビルドも作れますが、pop'n 10 より前の作品を入れる余裕はなく、実機では確認していません。HostFS 出力も PCSX2 用です。
- 最近の変更の一部は、ゲーム内での確認がまだです。[AGENTS.md](AGENTS.md) を参照してください。
- 保存済みのデフォルトキャラクターは、収録するキャラクターの構成に依存します。増減したビルドに替えたら選び直してください。
- 一部のキー音が見つからない曲が数曲あります。
- pop'n 14 には長押しノーツがないため、ディズニーチューンズの長押しは始点だけの通常ノーツになります。

## ファイル構成

| パス | 内容 |
|---|---|
| [tools/proto_stage3.py](tools/proto_stage3.py) | メインのビルドスクリプト |
| `tools/popn*.py`、`tools/songs*.py` | 各作品の読み込みと曲リスト |
| [tools/modmenu.py](tools/modmenu.py) | mod メニューとプレイ機能のパッチ |
| [tools/hslabel.py](tools/hslabel.py) | ハイスピードの値の画像 |
| [tools/fontext.py](tools/fontext.py) | 曲コメント用の漢字の追加 |
| [tools/charver.py](tools/charver.py) | 衣装の初出とキャラクターセレクトの並び |
| `tools/charbuild.py`、`tools/ps1*.py`、`tools/psplayer.py` | PS1・PSP のキャラクターと背景の変換 |
| [tools/hostfs.py](tools/hostfs.py) | HostFS 用フォルダの出力 |
| `tools/analysis/` | 解析用の補助ツール（`disasm.py` には `capstone` も必要） |
| `assets/` | portable / portable 2 用の AC 譜面データ |
| [AGENTS.md](AGENTS.md) | 開発の手引きと現在の状況 |
| [REPORT.md](REPORT.md) | 技術的な詳細と解析の記録 |
| [popn14-summary.md](popn14-summary.md) | 以前の pop'n 14 用パッチのまとめ |

## 謝辞

- [empress-megamix](https://github.com/marysiamzawka/empress-megamix): 全体の手法と HostFS 方式の参考
- [RemyWiki](https://remywiki.com/): 曲情報とバナー
- 日本語版 Wikipedia「pop'n musicの登場キャラクター」: キャラクターの初出の参考
- pop-toriaezu.com: AC 譜面データ
- libkirk / kirk-engine: PGD 復号処理の参考

## 免責事項

本プロジェクトを使用した時点で、以下に同意したものとみなします。

- **自己責任・無保証**: 本ソフトウェアは現状のまま、いかなる保証もなく提供されます。法令で認められる範囲で、データの消失、セーブデータの破損、機器やソフトウェアの不具合を含め、使用によって生じた損害について作者は責任を負いません。
- **サポートなし**: 問題が発生しても、作者へ問い合わせないでください。導入方法の質問や要望も受け付けていません。下記の企業や、PCSX2・RemyWiki・pop-toriaezu.com・Wikipedia の運営者にも、本プロジェクトについて問い合わせないでください。
- **企業とは無関係**: 本プロジェクトは、コナミおよびソニー・インタラクティブエンタテインメント（それぞれの関連会社を含む）とは一切関係なく、許可・後援・公認も受けていません。
- **自分のゲームだけを使用**: 正当に所有しているゲームから、自分で吸い出したイメージだけを使ってください。ゲームイメージ・BIOS・DLC・ダウンロード先の要求や共有はしないでください。
- **再配布・販売の禁止**: 生成した ISO や抽出したゲームデータの配布・アップロード・販売・商用利用はしないでください。個人での利用に限ります。
- **法令と規約の遵守**: ゲームの吸い出し・改造・復号に関する決まりは国によって異なります。適用される法令、使用許諾、Web サイトの規約の確認と遵守は、利用者の責任で行ってください。
- **バックアップ**: 使用前に、元のイメージ、メモリーカードなどの大切なデータをバックアップしてください。
- **配信・動画公開**: 映像や音声を公開する場合は、権利者のガイドラインを自分で確認してください。
- **変更・公開終了**: 予告なく仕様を変更したり、公開を終了したりすることがあります。
- **権利の帰属**: pop'n music、PlayStation、PSP をはじめとする名称・商標・楽曲・画像の権利は、それぞれの権利者に帰属します。これらの名称は、識別のためにだけ使用しています。

## ライセンス

本プロジェクトのソースコードとドキュメントは、**GNU General Public License v3.0 以降**（GPL-3.0-or-later）で公開します。この条件に従えば、商用も含めて、使用・改変・再配布ができます。配布するときは、同じライセンスを適用し、ライセンス本文と著作権表示を残し、変更したことを明記し、ソースコードを提供してください。詳しくは [LICENSE](LICENSE) をご覧ください。

ゲームデータ、生成した ISO、商標、`assets/` の AC 譜面データなどの第三者の素材は、このライセンスの対象外です。免責事項は、本プロジェクトのコードについて GPL が認める権利を制限するものではありません。
