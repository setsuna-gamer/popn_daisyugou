# AGENTS.md — pop'n music 家庭用 全曲統合（pop'n 14 ベース）引き継ぎ書

最終更新: 2026-12-06（4.74）

このファイルは、後から作業するエージェント向けの手引きです。技術的な詳細（各作品のデータ形式、アドレス、解析の経緯）は [REPORT.md](REPORT.md) にあります。まずこのファイル、次に REPORT.md の該当節を読んでください。

## 1. 目的

PS2 版 pop'n music 14 FEVER!（SLPM-66742）の ISO を Python スクリプトで改造し、家庭用 pop'n music 1〜13・BEST HITS! および PSP 版 pop'n music portable / portable 2（+DLC）の曲・キャラ・背景を追加した「全部入り」ISO を作ります。ユーザーは PCSX2 でテストします。

## 2. ユーザーとのやり取りのルール

- **日本語で応答する**。作業途中の出力（進捗報告）もなるべく日本語にする。
- **他エージェントと共同作業するため、`AGENTS.md` と `REPORT.md` を変更のたびに必ず最新へ更新する**。
- **利用者向け README は 3 言語**: `README.md`（英語）・`README.ja.md`（日本語）・`README.ko.md`（韓国語）。対応作品・ビルドオプション・mod メニュー・操作・必要環境を変えたら、3 つを同じ内容に揃えて更新する。免責事項（自己責任・問い合わせ不可・コナミおよびソニー・インタラクティブエンタテインメントとは無関係）は必ず残す。**動作確認は PCSX2 だけ・PS2 実機は非推奨（既定のビルドは 128MB 必須、実機は 32MB で増設不可）** の記述も残す（ユーザー指定）。
- **復号鍵を Git に入れない**（ユーザー決定）。DLC 用の鍵はローカルの `build/pgd_keys.local.json`（または環境変数 `POPN_PGD_KEYS`）に置く（書式は README）。
- **ライセンスは GPL-3.0-or-later**（`LICENSE`）。`assets/` の AC 譜面データは同梱するが、ライセンスの対象外。
- ユーザーは PCSX2 で自分でもテストする。ISO を上書きする前に PCSX2 が ISO を開いていないか確認する（開いたままだと書き出しが PermissionError で失敗する）。
- 指示を待たずに進めてよいと言われている作業が多い。ただし判断が分かれることは確認する。

## 3. ユーザーの決定事項（守ること）

1. **メモリは PCSX2 の 128MB モード**（PCSX2.ini `[EmuCore/CPU] ExtraMemory = true`、ユーザー側で設定済み）。ビルドは既定で 128MB 前提。`--ram32` で従来の 32MB 動作。
2. **すべて解禁**（EX 譜面・ee'MALL・隠し曲）。
3. **取り込んだ曲は旧曲扱い**（一覧のジャンル名は黒文字）。**PMP 以降（`--isopmp` / `--isopmp2`）をインポートする場合は pop'n 14 も最新作扱いではなくなるため、pop'n 14 の NEW マークを除去しジャンル名文字色を黒文字化する**（ee'MALL は維持）。
4. **重複曲は新しい版（音質の良い版）を動的に採用**。pop'n 13 も含め任意の作品組み合わせで動的に重複除外する。例外は 6（下記）。曲の重複判定は `proto_stage3.py` の `song_key`（ジャンル名 + NORMAL/HYPER ノーツ数）と、10 以前／15 以降はノーツ数、8 以前はジャンル名でも判定。表記違いやノーツ数微差ですり抜ける重複は各 `songs*.py` の `SAME_AS_NEWER` / `SAME_AS_PS2` で明示除外。逆に、重複ではないのに落ちる曲は `NOT_DUP` に書く（REPORT 4.56）（例: `songs10.SAME_AS_NEWER = {86}`、`songs_pmp2.SAME_AS_PS2 = {1, 75, 86}`）。
5. **pop'n 6（PS1）は音質が悪いので、6 にしか入っていない曲だけを 6 から取る**（11 曲、REPORT 6.8 / 6.10）。それ以外は他作品の版を使う。
6. **カテゴリ**: 作品別（1-3, 4-5, 6-7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20）、CS、BEMANI、TV ANIME など。並び順は `1-3 … 13, 14, 15, 16, 17, 18, 19, 20, Secret, My Best, TV ANIME, CS, BEMANI, ee'MALL, Level, Name, RANDOM`。トラウマパンクは `TV ANIME`。
   CS6 と AC8 の両方にあるポップンステージの曲（ハウスなど 4 曲）は CS だけ（REPORT 4.57）。
7. **他機種が初出の曲**（他機種ラベル 1〜9 付き）は **BEMANI カテゴリと、pop'n での初出カテゴリの両方**に入る。ラベルは BEMANI カテゴリでだけ表示。
8. **pop'n 11 のウラ譜面は「11」カテゴリ**。
9. **キャラクター・キャラクターセレクト**:
   - **同名・同衣装の重複キャラは新しいバージョンを採用**（別衣装は別キャラ扱い）。**立ち絵だけが違うものも別バージョンとして、その絵の作品の枠に入れる**（`charver.HARIAI`、REPORT 4.56）。
   - **ネームプレートは全作品ともゲーム内公式画像を優先**使用（未収録分のみ自動描画）。
   - 緑ボタンのバージョン絞り込みは収録作品ではなく **その衣装が初めて登場したバージョン** にする（同名でも衣装ごとに所属。`charver.py`）。**CS 曲が初出の衣装は番号ではなく「CS」の枠**（`charver.is_cs`。例: ななこそらまめ）、**版権曲の衣装は「TV / ANIME」の枠**（REPORT 4.53）。枠を切り替えたときの初期位置はその枠のミミ。
   - **同じ一覧（ALL・作品の枠・CS）の中では同名キャラ（版権を除く）を 1 つにまとめ、いちばん新しい衣装を出す**（ほかの衣装は黄ボタン。REPORT 4.67）。
   - **黄ボタンで同名キャラの別衣装へ**: 左 = 古い作品、右 = 新しい作品。**版権曲の衣装は同名でも別枠**（つながない）。
   - 各バージョンの並びは **その作品のキャラセレクトの並び順**。先頭は通常のミミ・ニャミ（版権衣装は除く）。
   - 7・8・PS1 の顔アイコンは丸いバッジではなく **キャラセレクトの 32×32 / 48×48 のアイコン** を使う。
   - **シリーズごとのミミ・ニャミ** をすべて選択可能にし、**ランダム（`?`）の右からミミ・ニャミで始まる並び順**にする（13〜7・BH（1 衣装）・PMP1（15 と白い帽子の 2 組）・PMP2・PS1 2〜4・5 ニャミ・6 ミミ）。
   - **デフォルトカラーは全キャラ 1P カラー**にする（`_canon_grid_ids`）。
   - **15 以降のバージョンアイコンは各作品のタイトルロゴ**（カテゴリ画像ではない。`categories.version_logo`: `categoryimage/logo/<n>.png` 優先、無ければ Web）をシート 6 の既存ページの空きに置いて表示する（ページを足すと VRAM で立ち絵に上書きされる）。
10. **MOD メニュー・プレイ機能（`modmenu.py`）**:
    - デフォルトは **キービーム 100%・レーン明度 100%・タイミング調整 0**。
    - **R-RANDOM**: オプション画面のランダムは OFF → RANDOM → R-RANDOM → MIRROR → S-RANDOM の順（ユーザー指定。逆送りは逆順）。R-RANDOM は表を混ぜずに、元の並び（1〜n−1 ずらす）か左右反転した並び（0〜n−1 ずらす）を半々に近い確率で選ぶ（ユーザー指定）。状態は cfg の `C_RRAND`、ゲームには RANDOM として見える。プレイ画面右下の表記は R-RAN（ユーザー指定）。対戦では純正のまま（REPORT 4.69）。
    - `SUDDEN+`（`-200..+90`、プレイ中 SELECT 着脱）、`LIFT`（`-200..0`、ボム位置連動）、`ROOF`（`0..340`、曲名の帯の下 y=30 から）。SUDDEN+ / ROOF の単位は 14 のレーンの高さ = 328（ユーザー指定、REPORT 4.70）、1 曲ごとのオートセーブ（既定 OFF、ゲームのオートセーブ ON 時のみ、リザルト画面の裏で保存画面なし）、リザルトに FAST / SLOW の回数、`FAST/SLOW`（各レーン判定文字上・同フェード）、`プログレッシブ表示`、自動ハイスピード（MAX/MIN/最長 BPM 選択＋純正風フォント `HI-SPEED x` 表示）、クイックリトライ（`1/3/5/7/9` + `2/4/6/8` + START で中断、リザルトでは同じ同時押しでオプション画面へ、ON/OFF 可能）、COOL 判定幅（±25ms（ms 単位で判定）か 14 標準の 2 択）・タイミング調整 1ms 刻み（ユーザー指定、REPORT 4.73）、フリーモード COOL 判定記憶、mod メニュー操作中の選曲画面入力遮断。
11. **配布対応（ローカル優先＋Web/自動生成フォールバック）**:
    - カテゴリアイコンはローカル `categoryimage/cropped/native/*.png` 優先、未配置時は Web ロゴ取得（8〜13・15〜20・BEMANI）または自動生成（1〜7・CS）。
    - バナーはローカル `assets/banners*` 優先、未配置時は `remybanners.py` で RemyWiki から取得（曲名とジャンル名が一致したページだけ、なければゲーム内画像・文字の代替。REPORT 4.61。対象は 1〜5・PMP1・PMP2、4 以前および低解像度な PMP1/PMP2 の高解像度化）。
12. **プレビュー**: プレビューを持たない作品（11〜1・BEST HITS!）は、BGM の一部に **5 ボタン譜面（なければ NORMAL）のキー音を重ねて** 自前で作る（`previewmix.py`、キー音は BGM の 0.6 倍）。12・13・PMP1・PMP2 はゲーム内のプレビューを使う。
13. **HYPER がない曲は HYPER なしのまま**（NORMAL で補わない）。バトル譜面だけは NORMAL から作る。
14. **曲コメント・アーティスト名**: ゲーム内の情報を最優先（PS1 2〜6 もゲーム内表記を使用）。ゲームにない場合だけ Web（RemyWiki など）。
15. **一覧のジャンル名**: 12・13・14 は元画像を使用。11 以前および PMP1/PMP2 は `genrefont.py`（`NotoSansJP-VF.ttf` 統一書体）で描画。

## 4. ビルド方法

全作品（14〜1 + BEST HITS! + PMP1 + PMP2 + DLC）フルビルド:

```powershell
# リポジトリのルートで実行。ディスクイメージの置き場所に合わせて書き換える
$PS2 = 'path/to/ps2'; $PS1 = 'path/to/ps1'; $PSP = 'path/to/psp'
python -u tools/proto_stage3.py $PS2/POPN14/Image.iso $PS2/POPN13/Image.iso build/popn14_mod.iso --iso12 $PS2/POPN12/Image.iso --isopmp2 $PSP/ISO/ULJM-05959.ISO --dlcpmp2 $PSP/GAME/ULJM05959 --isopmp $PSP/ISO/ULJM-05605.ISO --iso11 $PS2/POPN11/popn11.iso --iso10 $PS2/POPN10/Image.iso --iso9 $PS2/POPN9/popn9.iso --iso8 $PS2/POPN8/Image.iso --iso7 $PS2/POPN7/Image.iso --isobh $PS2/POPN_BESTHITS/Image.bin --iso6 $PS1/POPN6/POPNMUSIC6.BIN --iso5 $PS1/POPN5/SLPM_86937.BIN --iso4 $PS1/POPN4/POPNMUSIC4_APPEND.BIN --iso3 $PS1/POPN3/Image.bin --iso2 $PS1/POPN2/Image.bin --iso1 $PS1/POPN1/POPNMUSIC.BIN --isoanim $PS1/POPNMUSIC_ANIM/POPNMUSIC_ANIM.BIN --isodisney $PS1/POPN_DISNEY_TUNES/POPN_DISNEY_TUNES.BIN > build/log_mod.txt 2>&1
```

- 第 1 引数 = 14 の ISO、第 2 引数 = 13 の ISO、第 3 引数 = 出力（13 は省略でき、`14 出力 --iso13 …` の形でも渡せる）。
- キャッシュは `build/cache/`（sha1 名。音声の変換、IMAGE.DAT の展開 `plz_ent/`・圧縮 `plz_pack/` の結果）。中身のハッシュで引くので、変わったところだけが計算し直しになる（REPORT 4.74）。
- 出力 ISO は約 12GB（全作品入り）。`build/` の空き容量に注意。
- PCSX2 起動: `pcsx2-qt.exe -fastboot -- <iso>`。キー割り当て: Start = Enter、Select = Backspace、赤 = C、緑左右 = X / V、青左右 = D / F、黄左右 = S / G。

### HostFS 出力（ISO を作らず、フォルダから起動する）

上のコマンドの第 3 引数をフォルダ（例: `build/popn14_hostfs`）にして `--hostfs` を付けます。ほかの引数は同じです。`--hostfs` を付けなければ従来どおり ISO を出力します。

- 出力: `popn14.elf`（パッチ済み ELF）、`MODULES/`、`ICON/`、`IMAGE.DAT`、`SDP.DAT`、`SD/NNNN.{bank,chart,bgm,bin}`（SD.DAT の中身を 1 ファイルずつ、約 3,000 個）、`hostfs_files.tsv`（一覧と曲のジャンル名、各ファイルの sha1）。全作品で約 11GB。
- 再ビルドは中身が変わったファイルだけ書き換え、前回の一覧にあって今回ないファイルは消します。同じかどうかは一覧の sha1 で判定し、一覧より後に書き換えられたファイルだけ読み比べます。
- SD ファイルは、元のセクタ数（2048 バイト単位）以下の大きさなら 1 つだけ差し替えられます（足りない分は 0）。大きくする場合は再ビルドが必要です（読み込む長さは ELF 内の表で決まる）。曲の増減で番号がずれます。
- **PCSX2 の設定**: 設定の Emulation にある「Enable Host Filesystem」を ON（`PCSX2.ini` の `[EmuCore] HostFs = true`）。128MB モード（`[EmuCore/CPU] ExtraMemory = true`）も ISO と同じく必要です。
- **起動**: ディスクを指定せず ELF を起動します（GUI では「Start File」で `popn14.elf` を選ぶ）。`host:` のルートは ELF のあるフォルダです。

```powershell
& pcsx2-qt.exe -elf path/to/popn14_hostfs/popn14.elf
```

- ELF 起動では PCSX2 が別のゲーム（シリアル `popn14`）とみなすので、ISO に付けたゲーム別設定（パッチ・画面比率など）は引き継がれません。メモリーカードは共通で、保存先フォルダも ISO 版と同じです。
- 不具合の調査: PCSX2 のログ（EE コンソール）に `hostfs:` で始まる行が出ます（起動時の件数、開けない・読めないファイル）。

## 5. ファイル構成（tools/）

| ファイル | 役割 |
|---|---|
| proto_stage3.py | **メインのビルド**。全作品の曲・キャラ・背景を集め、14 の ELF・IMAGE.DAT・SD.DAT・SDP.DAT を再構築して ISO を書き出す |
| proto_stage2.py | P13（11〜13 の読み込み）、共通ユーティリティ（read_entry, SpriteDef, cut_preview 等） |
| proto_stage1.py | chart_info など初期の共通関数 |
| songsprites.py | 曲画像（曲名・アーティスト・ジャンル名・バナー）とキャラアイコンのストリーム／メモリ常駐キャッシュ（MIPS コード生成） |
| charbuild.py | PSP/PS1 キャラ・背景・ネームプレートを pop'n 14 IMAGE.DAT 形式へ変換（`compose_aes_action`, `build_anim_entry`, `build_portrait_entry`, `build_bg_entry` 等） |
| ps1char.py | PS1（1〜6）曲への PS2 実キャラ割り当て・PS1 専用 7 キャラのネイティブ変換・PS1 背景変換 |
| categories.py | 作品別カテゴリの定義とアイコン（`categoryimage/cropped/native/*.png` 優先） |
| genrefont.py | 一覧のジャンル名（`NotoSansJP-VF.ttf` 統一書体）と曲名テキスト描画 |
| previewmix.py | キー音入りプレビューの生成 |
| adpcm.py | PS-ADPCM のデコード・エンコード・リサンプル |
| popn_pmp.py / songs_pmp.py | pop'n music portable（PSP、AC15 譜面復元・`PPHD`・ATRAC3+・キャラアニメ変換） |
| rrandom.py | R-RANDOM の絵（純正の S-RANDOM / S-RAN の S を R に置き換え、オプション画面のシート 69 / 70 とプレイ画面右下のシート 642 / 634 の空きに置く。REPORT 4.69） |
| hslabel.py | ハイスピードの値の絵（オプション画面・プレイ画面）を純正の字形から作る（REPORT 4.49） |
| charver.py | キャラの初出（衣装ごと）・同名キャラのまとまり・各作品のキャラセレクトの並び（REPORT 4.48） |
| psplayer.py | PMP1 / PMP2 のキャラアニメ（層・キーフレーム）を pop'n 14 の本体シートへ移す（REPORT 4.47） |
| popn_pmp2.py / songs_pmp2.py | pop'n music portable 2（PSP + DLC、AC16〜20・`EXTRA_CHARTS` 譜面統合・AES アニメ合成・192×240 ポートレート連結） |
| pgd.py | PSP DLC（`POPDLxxx`）の PGD 復号（AES は Windows では bcrypt.dll、macOS・Linux では `cryptography`）。鍵は同梱せず `build/pgd_keys.local.json`（または `POPN_PGD_KEYS`）から読む |
| remybanners.py | ローカル優先＋RemyWiki／公式 HP からの高解像度バナー取得（pop'n 1〜4・PMP1・PMP2 対応） |
| popn10.py / songs10.py | pop'n 10 の読み込み / 曲振り分け（`SAME_AS_NEWER`） |
| popn9.py / songs9.py | pop'n 9（CS9 `vol==0` 補正含む） |
| popn8.py / songs8.py | pop'n 8（旧形式バンク変換 `bank14_old`） |
| popn7.py / songs7.py | pop'n 7（旧レーン形式譜面変換 `chart7`） |
| popnbh.py / songsbh.py | BEST HITS!（CD イメージ） |
| popn6.py / songs6.py | pop'n 6（PS1、6 専属 11 曲＋別アレンジ `ALT_ARR`） |
| popn5.py / songs5.py | pop'n 5（PS1）。PS1 共通の譜面・バンク（`sample_base` 自動取得）・XA 変換 |
| popn4.py〜popn1.py / songs4.py〜songs1.py | pop'n 4・3・2・1（PS1）の読み込みと曲振り分け |
| popn_anim.py / songs_anim.py | pop'n music アニメーションメロディ（PS1、`--isoanim`、曲名ベース重複除外で専属 12 曲・公式ロゴバナー・専用背景） |
| popn_disney.py / songs_disney.py | pop'n music ディズニーチューンズ（PS1、`--isodisney`、全 14 曲・DP01 譜面・キープポップ君始点通常ノーツ化・公式バナー・専用背景） |
| ps1snd.py / xa.py / tim.py / pak.py / ps1lz.py | PS1 サウンド・CD-XA・TIM・POPDATA.PAK 展開 |
| iso.py | ISO / BIN（2352 バイトセクタ）読み込み |
| hostfs.py | `--hostfs` 出力。仮想ディスク（MIPS コード、libcdvd の 4 関数を差し替えて `host:` のファイルを読む）とフォルダ書き出し（REPORT 10） |
| comments_old.py | 8・7・BH の曲コメント |
| modmenu.py | ハイスピード 0.1 刻み、自動ハイスピード、mod メニュー（2+4+6）、キャラセレクト緑ボタンバージョン切替、FAST/SLOW、判定調整 4ms 等（REPORT 4.26） |
| songs11.py / songs12.py / songs13.py | 11〜13 の曲振り分け |
| fonts.py | フォントの選択（候補のうち最初に見つかったもの。`fonts/`・Windows・macOS・Linux のフォントフォルダをファイル名で探す。見つからなければ `require()` でビルドの最初に止める、REPORT 4.68） |
| build_release.py | 配布用パッケージ（PyInstaller、`build/release/`。今の OS 用: Windows は zip、macOS・Linux は tar.gz と `.sha256`、REPORT 4.66 / 4.68） |
| （ルート）.github/workflows/release.yml | GitHub Actions。タグの push で Windows・macOS・Linux のパッケージを作ってリリースに付ける（リリースがなければ `.github/release-notes.md` から作る）。手動実行は Artifacts だけ。版は `requirements-release.txt`（REPORT 4.68） |
| fontext.py | 曲コメントの、純正にない字（第 2 水準の漢字）を足す（REPORT 4.55） |
| ps1anim.py | PS1 pop'n 6 のキャラアニメ（AE 形式、`POPDATA #7..#67`）を pop'n 14 本体シートへ変換（REPORT 4.34） |
| ps1old.py | PS1 pop'n 1〜4 の画像バンク（Konami LZ・タイル／セル）・アクション表・曲→キャラ番号・ネームプレート。pop'n 1〜4 の曲の担当キャラを元データから決めて本物のアニメにする（REPORT 4.35 / 4.36） |

## 6. 現在の状況（2026-11-27 時点）

- **配布物は GitHub Actions で作る**（2026-12-02〜、REPORT 4.68）: 版のタグ（例: `261203.1`）を push すると 3 つの OS 用が付く。リリースの説明を自分で書くときは、タグの push より前に `gh release create` しておく（ワークフローは既存のリリースにはファイルを足すだけ）。macOS は Intel のランナー（`macos-15-intel`）で作る（arm64 は混んでいて 4 回とも割り当てられなかった）。失敗した OS は再実行してから `gh release upload` する。Linux 版は glibc 2.35 以上。
- **最新の HostFS ビルド（2026-12-06）**: `build/popn14_hostfs_cool/`（REPORT 4.73 の COOL 判定幅 ±25ms / 14 標準とタイミング調整 1ms 刻み入り。全 968 曲。PCSX2 では未確認）。再ビルドは約 4 分半（REPORT 4.74）。
- **1 つ前の HostFS ビルド（2026-12-05）**: `build/popn14_hostfs_ks/`（REPORT 4.71 の PMP1 / PMP2 キー音の切り替え修正入り）。
- **2 つ前の HostFS ビルド（2026-12-05）**: `build/popn14_hostfs_rr/`（REPORT 4.69 の R-RANDOM とプレイ画面右下の R-RAN 入り。全 968 曲。PCSX2 でレーンの表が元の並び・左右反転の両方になることを確認。R-RAN の表示は未確認）。
- **最新リリース 261206.1**（2026-12-06、REPORT 4.74 まで）: COOL 判定幅 ±25ms（ms 単位で判定）/ 14 標準、タイミング調整 1ms 刻み、ビルドの短縮（再ビルド約 4 分半）。GitHub Actions で 3 つの OS 用を作成。
- **リリース 261205.1**（2026-12-05、REPORT 4.71 まで）: R-RANDOM（オプション画面・プレイ画面右下の R-RAN）、SUDDEN+ / ROOF の 328 基準、PMP1 / PMP2 のキー音の切り替え修正入り。GitHub Actions で 3 つの OS 用を作成（SUDDEN+ / ROOF の修正と 4.71 のキー音の修正を入れるため、タグを 2 回付け替えてファイルを差し替えた）。
- **リリース 261204.1**（2026-12-04、REPORT 4.68 まで）: GitHub Actions で作った最初のリリース（Windows・macOS（Intel）・Linux）。ゲームのビルド内容は 261202.1 と同じ。
- **リリース 261202.1**（2026-12-02、REPORT 4.67 まで）: 配布物の exe で 14+13 の HostFS ビルドが完了することを確認（全作品ビルドの ISO は未作成）。
- **リリース 261201.1**: GitHub の setsuna-gamer/popn_daisyugou（公開）。配布物は `tools/build_release.py` の zip だけ（ISO・ゲームデータは公開しない）。exe の全作品ビルドの ISO は `build/popn14_mod_261201.1.iso`（6,622,074 セクタ、PCSX2 で起動〜プレイ開始を確認）。
- **最新の HostFS ビルド（2026-12-01）**: `build/popn14_hostfs_anim25/`（REPORT 4.67 まで。全 968 曲。PCSX2 で起動・プレイ開始・キャラセレクト（上の文字表示なし）を確認。新しいバナー取得の結果は画面では未確認。ISO 版は未作成）。
- **1 つ前の HostFS ビルド（2026-12-01）**: `build/popn14_hostfs_anim24/`（REPORT 4.60 まで。全 968 曲。PCSX2 で確認済み: たまゆらの切り取り、リザルトのクイックリトライ（フリー・チャレンジ）、マジカル★４・ポップンドリームの映像。ISO 版は未作成）。
- **最新の ISO ビルド（2026-11-30）**: `build/popn14_mod_anim14.iso` と `build/popn14_hostfs_anim14/`（REPORT 4.51〜4.53 の修正入り）。HostFS 版を PCSX2 で確認済み: ハイスピードの表示と変更（1.0〜10.0）・デフォルトキャラ・黄ボタンのジャンプ・キャラセレクトの初期位置と並び。未確認: キー音の修正 21 曲の耳での確認、2 人用のハイスピード表示（シート 70）、対戦の 1P / 2P キャラの控え、ISO 版の起動。
- **1 つ前のビルド（2026-11-29）**: `build/popn14_mod_anim13.iso`（`6561429 sectors`、`build_anim_entry … shrunk` は 0 件）— REPORT 4.38〜4.49 の修正入り（4.48 = キャラセレクトの初出・並び・黄ボタン・顔アイコン、4.49 = ハイスピード表示）。PSP キャラはポップンドリーム（PMP2 85）だけ定義が大きすぎて従来のコマ方式。実機確認待ち: リザルト裏のオートセーブ、PMP/PMP2 キャラの表示、SUDDEN+ の SELECT、LIFT の対象、リザルトの FAST/SLOW（右下・リザルトのみ）。
- **最新の HostFS ビルド（2026-11-29）**: `build/popn14_hostfs_anim13/`（anim13 と同じ内容、3,034 ファイル）。PCSX2 では未確認。
- **以前の成功ビルド（2026-11-27 13:25）**: `build/popn14_mod.iso`（12.47 GB、`6,539,593 sectors`、ログ `build/log_mod.txt`）— **全作品フル構成（14〜1 + BEST HITS! + PMP1 + PMP2 + DLC + アニメロ専属 12 曲 + ディズニーチューンズ 14 曲、全 957 曲・バージョン 1〜20 網羅）**で成功済み。
  - 直近の全修正をすべて ISO に反映済み：
    1. `popn_pmp2.py`: 4bpp リニア GIM の `palign` バイト単位修正（`pmp2_an_v6:`、`Ergosphere` 等の煙・音符レイヤー横縞解消）
    2. `popn_pmp.py`: PMP1 キャラアイコン（`CHRICON_R.BIN` `64×64` 内の透明余白）をトリミングしてから `32×32` へフィットするよう修正（アイコン縮小の解消）
    3. `popn8.py`: pop'n 8 公式ネームプレート 1 ページ再パッキング（これだけではプレイ画面の紫四角は直らず、2026-11-28 に本体シートへの統合で修正。下記）
    4. `ps1char.py`: PS1（1〜6）全 106 エントリの曲⇔担当キャラ全件監査・45 曲以上の誤割当＆p6 TIM 番号ズレ修正（REPORT 4.31）
    5. `popn_anim.py` / `popn_disney.py`: PS1 アニメーションメロディ（`--isoanim`、曲名ベース重複除外で専属 12 曲）・ディズニーチューンズ（`--isodisney`、全 14 曲・DP01 譜面・キープポップ君は始点のみ通常ノーツ変換）取り込み対応（REPORT 4.32）
- 実機（PCSX2）での確認待ち項目:
  1. PMP2 4bpp リニア GIM（`Ergosphere` 等の煙・音符レイヤー）および PMP1 キャラアイコンサイズ
  2. pop'n 7・8・BEST HITS!・PSP・PS1 キャラのプレイ画面ネームプレート表示と、紫の四角が出ないこと（例: `ラテン / El Pais del sol`、2026-11-28 修正）
  3. PS1（1〜6）の曲⇔担当キャラ一致、および新規追加のアニメロ 12 曲・ディズニーチューンズ 14 曲（`TV ANIME` カテゴリ）の譜面・キー音・BGM・背景・バナー
  4. `J-TEKNO REMIX`・`Over the hill` のキー音・ローリィ縦紫帯解消、pop'n 14 NEW マーク除去＆黒文字化、キャラセレクト 15〜20 ロゴ・1P デフォルト・ランダム右からミミ→ニャミ並び順

## 7. 残りの作業

1. 最新フルビルド（`build/popn14_mod.iso`・931 曲）の PCSX2 実機確認。
2. pop'n 5 の別アレンジ 71（キューバングルーヴ EX らしい未完成レコード）の扱い。ハイテンション（pop'n 5）の不具合内容の確認。
3. キー音が一部見つからない曲（11 の 1 曲、10・11 の重複 1 曲、8 の 5 曲）の調査。
4. 6 のアーティスト名のゲーム内画像（#579〜）対応（現在は RemyWiki 表記テキストを描画）。
5. HostFS 出力（`--hostfs`、`build/popn14_hostfs/`）の PCSX2 実機確認（起動・選曲・プレイ・読み込み速度・セーブ）。実装と PC 上の照合は済み（REPORT 10.6）。

## 8. 注意点・はまりどころ

- `charbuild.py` の `PAGE_HDR` は **16 バイト**（`<HHIII`）。20 バイトにすると全テクスチャが 4 バイトずれて縦縞ノイズになる。
- `popn_pmp2.py` の `decode_gim()` における `palign`（16 等）は **バイト単位**（4bpp では 32px 単位）。ピクセル単位で計算すると 4bpp リニア GIM（煙・エフェクト等）が横縞に崩れる。
- **キャラのスプライト参照（ネームプレート `w[2]/w[3]`、顔 `w[6..9]`）は必ず本体シート `w[13]` 内を指すこと**。`w[14+2j]` はスプライトではなくアクション枠 `j` のアクション番号（ポインタ表の添字）なので書き換えないこと。プレイ画面は本体シートしか読み込まないため、別シートを指すと名前が出ず、レーン上に紫の四角などのゴミが描かれる。`proto_stage3.attach_char_sprites` が `charbuild.attach_sprites`（本体シートに 1 ページ追加）で処理する（REPORT 4.33）。`pop'n 7〜10`・BEST HITS! の顔 `w[6]/w[8]` も同関数が公式アイコンに差し替える（`char11_words` の 1/2 固定は顔ではない）。
- `proto_stage3.port()` と `attach_char_sprites` は IMAGE エントリを **(source.ver, 番号)** で記録する。仮想ソース（`PS1CharSource` 等）の `ver` は実在の作品番号（1〜20）や他の仮想ソース（50 / 60 / 70 / 71）と重ねないこと（pop'n 1〜4 のアニメ用ソースを 7 にしていたため pop'n 7 と衝突し、ラテンのオプション画面がアップルキッドになった）。
- UI シート（例: シート 6）にページを足さないこと。ゲームは元のページ分しか VRAM を確保しないので、足したページは他の画像（立ち絵など）で上書きされる。既存ページの空きに置く（`categories.place_icons`）。
- pop'n 5 の曲表はゲームでは `SONG_TAB` の 0x18 バイト前から 32 バイト区切り。`Disc5.recs` は属性（w4〜w15）を付け直した後の値で、キー音セットは `w[4]`、レベルは `w[7]`。
- PS1 のキー音: デチューン（e0）は 4 倍、音量は d5（d7 は ADSR）、パンは ±20 が左右いっぱい。曲ごとのキー音 / BGM 音量は `popn5.key_volume` で反映（REPORT 4.39）。
- PS1 の XA 表の 5 番目の値（FIX）はゲームが再生開始時に飛ばすセクタ数。`popn5.bgm14_ps1` で同じだけ BGM の頭を捨てる（REPORT 4.38）。
- バンクのサンプルのレート符号は `previewmix.sf_rate` の一般式で解釈する（固定表だけだと 0x4102 等で音程がずれる）。
- **アクション枠**: 0 FEVER、1 GOOD、2 GREAT、3・4 おじゃま、5 負け、6 BAD、7 通常、8 勝ち、9 FEVER 勝ち（REPORT 4.47）。枠 7 がプレイ中の普段の姿。
- アクションの長さは「次のポインタの直前の記録」から読まれる。アクションは共有せずポインタの順に並べ、余ったポインタは終端を指す（REPORT 4.59）。
- PSP キャラは `psplayer.py` で層のまま純正形式へ移す（ログの `psp layers` を確認）。PMP1 の名前・ネームプレートはキャラの表の番号で引く（REPORT 4.47）。
- ハイスピードの表示は純正の ×2.5 の絵を書き換えている（`hslabel.py`、シート 69 / 70 / 8 とプレイ画面 642 / 634）。オプション語のハイスピードのビットは常に 0x10 で、実際の速さは速度フックが決める（REPORT 4.49 / 4.51）。値は 1.0〜10.0 で OFF はない（純正の OFF は ×1.2）。
- シート → スロット表（`slotmap`）は古い値が残る。0xff でなくても、そのシートが今載っているとは限らない。テクスチャの控えに書く前に、スロットの記録をシートの定義と照合すること（REPORT 4.51）。
- キャラ番号は 256 を超える。1 バイトの変数・セーブ項目・`andi 0xff` が残っていると別のキャラになる（`PLAYER_CHAR_SITES` / `CHAR_GP_SITES` / `DEFAULT_CHAR_SITES` / `CHAR_BYTE_MASKS`）。
- デフォルトキャラはキャラ番号でセーブされる。キャラを増減すると番号がずれ、保存済みの設定は別のキャラになる（選び直しが必要）。
- 選曲の黄ボタン: 単押し（離したとき）で 1 レベル / 1 文字ずつ、長押しは純正どおり（レベル 5 ごと / 五十音の行）、左右同時で譜面切り替え（REPORT 4.52）。
- キャラセレクトには担当曲のない衣装も入れる（`charver.EXTRA_BH` / `EXTRA_PS2` など、REPORT 4.55）。自動の重複判定をしないもの = `CURATED`。
- 判定の時刻の単位は 4 ms（ノーツ・叩いた時刻とも ms >> 2）。タイミング調整・純正の判定しきい値はこの単位（REPORT 4.72）。COOL（±25 ms のとき）は mod で ms のずれを記録して判定する。タイミング調整は ms の時計から引いてから 4 ms 単位にして 1 ms 刻みにしている（`CLK_SITES` / `COOL_REC_SITES` / `ADJ_GET_SITES`、REPORT 4.73）。
- キー音の切り替え（譜面の種別 2）は、ノーツより前に置くこと（同じレーンの前のノーツとの中間）。ノーツと同じ時刻に置くと、早めに叩いたときに前の音が鳴る（PMP1 / PMP2 の `reconstruct_ac_chart`、REPORT 4.71）。
- バンクの音量（+8 / +9）が 0 だとキー音が鳴らない。曲表の音量欄は、譜面のない難易度や CS 曲では 0 のことがある（REPORT 4.51）。
- キャラの初出（`charver.py`）: 9〜13 の記録のビットは、その作品番号までしか作品を表さない。新しいキャラを足して表示が違うときは `charver.VER` に書く（REPORT 4.48）。
- バナーの Web 取得は「曲名もジャンル名も一致したページ」だけを使う。見つからないときに条件を緩めず、表記差は `remybanners._GENRE_ALIAS` / `_GENRE_FOLD` に足すこと。
- キャラの大きさ: PS1（1〜6）変換キャラは縦等倍（ユーザー指定）。PMP/PMP2 も等倍（座標は 14 と同じ: 枠 128×256、足元 y = 246）。`charbuild.crop_psp_frames` で枠の外を切り落とす。`build_anim_entry` のページ数が足りないと自動縮小されて小さく浮くので、ログの `shrunk` を確認すること。本体シートはネームプレート込みで最大 7 ページ（プレイ画面のページ枠は全部で 32 枚、REPORT 4.43）。
- PMP2 の AES の層: `rec[1] == 3` は入れ子のアクション（`rec[5]` = アクション番号）。キーフレームは種別（1 アンカー・2 拡大・3 回転・4 位置・5 不透明度）で引く（`charbuild._aes_tracks`）。GIM は直接色の形式 0〜3 もあり、1 つの GIM に絵が 2 枚入っていることもある（最初の絵を使う）。種別 6 は加算合成の強さ。PMP1 も同じ合成（キーフレームの基準はヘッダー +8）（REPORT 4.40 / 4.42）。
- キャラシートには、ヘッダーのページ数より実サブファイルが多いものがある（13 `#440`、12 `#418`、8 `#534`）。ページ追加は必ず末尾に行う。
- pop'n 1〜4 の曲の担当キャラは `PS1_SONG_CHAR` ではなくディスクの元データ（`ps1old.song_char`）で決まる。`--iso1`〜`--iso4` が必要。
- PS1 変換キャラ（`ps1char.build_from_portrait`）は横幅を 6/7 にして幅 128 のプレイ枠に収める。`pop'n 6` の胸像は `bust=True`（下端 y=256 に固定、跳ねない）。`pop'n 6` のアイコン番号はポートレート番号 +758（`#729` まで）と +720（`#813` 以降）で、`#1564` 以降はアイコンではなく曲バナー。
- `charbuild.py` の `build_anim_entry` は純正 pop'n 14 互換として **ポインタ数 12 本**・`off_a` に 48 バイト終端センチネル `(0xfffe, -1, 0, ...)`・`off_b = 0` を出力すること（`off_a`/`off_b` に `start` を入れるとプレイ画面に紫帯等のゴミオーバーレイが出る）。
- PS1 バンクの先頭 4 バイトはビッグエンディアンの `(sample_base << 4)`。`0x20` 固定にせずヘッダから自動取得すること（`popn5.bank14_from`）。
- PS1 譜面（pop'n 5 `ty==1` / pop'n 6 `ty==3`）の `1 <= v < 32` はキャラモーション指示であり無音ではない。`v == 0` のみ無音に変換すること。
- `pop'n 9` の CS 新曲（`idx=67..98`）は曲テーブルの音量欄が `0`。そのまま `bank14(..., 0)` に渡さず既定音量（106）で補うこと。
- PMP1 の層の画像番号 `rec[5]` は 1 を引く（PMP2 は引かない。入れ子の番号はどちらも引かない）。入れ子は拡大・回転・不透明度・時間の伸縮も反映する（REPORT 4.45）。
- `modmenu.py` の状態領域（`S_*`）は大きさに注意して割り当てること（`S_SP2` は 8 バイト × 2 人。SUDDEN+ のフラグと重なっていて付け外しが効かなかった、REPORT 4.45）。
- 描画の種類は優先順位で見分ける（LIFT は `lift_prio`。プレイ画面の一覧は REPORT 4.46）。位置だけで選ぶと背景や曲名まで巻き込む。PCSX2 のセーブステートから描画リストを読める。
- 場面を途中で抜けるときは、純正と同じくタイルを閉じて画面を控えてから（0x1291c0 → 0x13c7d0 → 0x13c760）。控えないと暗転する（REPORT 4.65）。
- 特定の場面だけに描くときは、場面のハンドラ −0x7940(gp) の番地とフェード（−0x79c4 / −0x79c8）で判定する（REPORT 4.45）。
- セーブデータは `patch_save` で移してある。MOD のコードで元の番地（0x1a53a40〜）を直接使わないこと（`cfg` / `adj` からの差で求める）。
- 保存処理 0x1e9570 は単独では動かない。0x1ea430（初期化）・0x1ea410（後始末）と、別スレッドから毎フレームの 0x1ea3d0 が要る。成績がセーブデータに書かれるのはリザルトの最初 0x156820（REPORT 4.44）。
- 名前順の並べ替えは曲のレコードのジャンル名の文字列で行われる。漢字・ひらがなのジャンル名は `genrefont.GENRE_READING` の読み（カタカナ）をレコードに書く（画像は元の表記）。新しい漢字のジャンル名を取り込んだら表に足すこと（REPORT 4.41）。
- 曲名・アーティスト名の画像は元の表記（`title_display` / `artist_display`）で描き、cp932 にない字はレコードの文字列だけ代用する（`genrefont.to_cp932`）。
- 一覧のジャンル名は **全角** にすること（半角混在で選曲画面のソートがハングする。`genrefont.full()` を通す）。
- キャラセレクト行生成（`proto_stage3.py` `_canon_grid_ids`）では統合 `char_id` で `sorted()` しないこと（2P カラーが先頭に入れ替わる原因）。
- `proto_stage3.py` の ELF 書き換えには `ins_set` ではなく `struct.pack_into('<I', elf, fo(va), word)` を使う。
- Windows 上の PowerShell でログをリダイレクトすると UTF-16LE になる場合があるため、Python から読む際は BOM / エンコーディング（cp932 / utf-16）に注意。
