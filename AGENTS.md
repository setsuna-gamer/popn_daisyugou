# AGENTS.md — pop'n music 家庭用 全曲統合（pop'n 14 ベース）引き継ぎ書

最終更新: 2026-11-27

このファイルは、後から作業するエージェント向けの手引きです。技術的な詳細（各作品のデータ形式、アドレス、解析の経緯）は [REPORT.md](REPORT.md) にあります。まずこのファイル、次に REPORT.md の該当節を読んでください。

## 1. 目的

PS2 版 pop'n music 14 FEVER!（SLPM-66742）の ISO を Python スクリプトで改造し、家庭用 pop'n music 1〜13・BEST HITS! および PSP 版 pop'n music portable / portable 2（+DLC）の曲・キャラ・背景を追加した「全部入り」ISO を作ります。ユーザーは PCSX2 でテストします。

## 2. ユーザーとのやり取りのルール

- **日本語で応答する**。作業途中の出力（進捗報告）もなるべく日本語にする。
- **他エージェントと共同作業するため、`AGENTS.md` と `REPORT.md` を変更のたびに必ず最新へ更新する**。
- ユーザーは PCSX2 で自分でもテストする。ISO を上書きする前に PCSX2 が ISO を開いていないか確認する（開いたままだと書き出しが PermissionError で失敗する）。
- 指示を待たずに進めてよいと言われている作業が多い。ただし判断が分かれることは確認する。

## 3. ユーザーの決定事項（守ること）

1. **メモリは PCSX2 の 128MB モード**（PCSX2.ini `[EmuCore/CPU] ExtraMemory = true`、ユーザー側で設定済み）。ビルドは既定で 128MB 前提。`--ram32` で従来の 32MB 動作。
2. **すべて解禁**（EX 譜面・ee'MALL・隠し曲）。
3. **取り込んだ曲は旧曲扱い**（一覧のジャンル名は黒文字）。**PMP 以降（`--isopmp` / `--isopmp2`）をインポートする場合は pop'n 14 も最新作扱いではなくなるため、pop'n 14 の NEW マークを除去しジャンル名文字色を黒文字化する**（ee'MALL は維持）。
4. **重複曲は新しい版（音質の良い版）を動的に採用**。pop'n 13 も含め任意の作品組み合わせで動的に重複除外する。例外は 6（下記）。曲の重複判定は `proto_stage3.py` の `song_key`（ジャンル名 + NORMAL/HYPER ノーツ数）と、10 以前／15 以降はノーツ数、8 以前はジャンル名でも判定。表記違いやノーツ数微差ですり抜ける重複は各 `songs*.py` の `SAME_AS_NEWER` / `SAME_AS_PS2` で明示除外（例: `songs10.SAME_AS_NEWER = {86}`、`songs_pmp2.SAME_AS_PS2 = {1, 75, 86}`）。
5. **pop'n 6（PS1）は音質が悪いので、6 にしか入っていない曲だけを 6 から取る**（11 曲、REPORT 6.8 / 6.10）。それ以外は他作品の版を使う。
6. **カテゴリ**: 作品別（1-3, 4-5, 6-7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20）、CS、BEMANI、TV ANIME など。並び順は `1-3 … 13, 14, 15, 16, 17, 18, 19, 20, Secret, My Best, TV ANIME, CS, BEMANI, ee'MALL, Level, Name, RANDOM`。トラウマパンクは `TV ANIME`。
7. **他機種が初出の曲**（他機種ラベル 1〜9 付き）は **BEMANI カテゴリと、pop'n での初出カテゴリの両方**に入る。ラベルは BEMANI カテゴリでだけ表示。
8. **pop'n 11 のウラ譜面は「11」カテゴリ**。
9. **キャラクター・キャラクターセレクト**:
   - **同名・同衣装の重複キャラは新しいバージョンを採用**（別衣装は別キャラ扱い）。
   - **ネームプレートは全作品ともゲーム内公式画像を優先**使用（未収録分のみ自動描画）。
   - 緑ボタンのバージョン絞り込みは収録作品ではなく **そのキャラが初めて登場したバージョン** にする。
   - **シリーズごとのミミ・ニャミ** をすべて選択可能にし、**ランダム（`?`）の右からミミ・ニャミで始まる並び順**にする（13〜7・BH（1〜4 衣装）・PMP1・PMP2・PS1 5 ニャミ・6 ミミ）。
   - **デフォルトカラーは全キャラ 1P カラー**にする（`_canon_grid_ids`）。
   - **15 以降のバージョンアイコンは各作品のタイトルロゴ**（`categoryimage/cropped/native/15.png`〜`20.png`）をシート 6 Page 2 経由で表示する。
10. **MOD メニュー・プレイ機能（`modmenu.py`）**:
    - デフォルトは **キービーム 100%・レーン明度 100%・タイミング調整 0**。
    - `SUDDEN+`（`-270..+90`、プレイ中 SELECT 着脱）、`LIFT`（`-200..0`、ボム位置連動）、`ROOF`（`0..400`）、`FAST/SLOW`（各レーン判定文字上・同フェード）、`プログレッシブ表示`、自動ハイスピード（MAX/MIN/最長 BPM 選択＋純正風フォント `HI-SPEED x` 表示）、クイックリトライ（`1/3/5/7/9` + `2/4/6/8` 中断、ON/OFF 可能）、フリーモード COOL 判定記憶、mod メニュー操作中の選曲画面入力遮断。
11. **配布対応（ローカル優先＋Web/自動生成フォールバック）**:
    - カテゴリアイコンはローカル `categoryimage/cropped/native/*.png` 優先、未配置時は Web ロゴ取得（8〜13・15〜20・BEMANI）または自動生成（1〜7・CS）。
    - バナーはローカル `assets/banners*` 優先、未配置時は `remybanners.py` で RemyWiki / 公式 HP から取得（4 以前および低解像度な PMP1/PMP2 の高解像度化）。
12. **プレビュー**: プレビューを持たない作品（11〜1・BEST HITS!）は、BGM の一部に **5 ボタン譜面（なければ NORMAL）のキー音を重ねて** 自前で作る（`previewmix.py`、キー音は BGM の 0.6 倍）。12・13・PMP1・PMP2 はゲーム内のプレビューを使う。
13. **HYPER がない曲は HYPER なしのまま**（NORMAL で補わない）。バトル譜面だけは NORMAL から作る。
14. **曲コメント・アーティスト名**: ゲーム内の情報を最優先（PS1 2〜6 もゲーム内表記を使用）。ゲームにない場合だけ Web（RemyWiki など）。
15. **一覧のジャンル名**: 12・13・14 は元画像を使用。11 以前および PMP1/PMP2 は `genrefont.py`（`NotoSansJP-VF.ttf` 統一書体）で描画。

## 4. ビルド方法

全作品（14〜1 + BEST HITS! + PMP1 + PMP2 + DLC）フルビルド:

```powershell
cd path/to/popn_daisyugou
python -u tools/proto_stage3.py path/to/ps2/POPN14/Image.iso path/to/ps2/POPN13/Image.iso build/popn14_mod.iso --iso12 path/to/ps2/POPN12/Image.iso --isopmp2 path/to/psp/ISO/ULJM-05959.ISO --dlcpmp2 path/to/psp/GAME/ULJM05959 --isopmp path/to/psp/ISO/ULJM-05605.ISO --iso11 path/to/ps2/POPN11/popn11.iso --iso10 path/to/ps2/POPN10/Image.iso --iso9 path/to/ps2/POPN9/popn9.iso --iso8 path/to/ps2/POPN8/Image.iso --iso7 path/to/ps2/POPN7/Image.iso --isobh path/to/ps2/POPN_BESTHITS/Image.bin --iso6 path/to/ps1/POPN6/POPNMUSIC6.BIN --iso5 path/to/ps1/POPN5/SLPM_86937.BIN --iso4 path/to/ps1/POPN4/POPNMUSIC4_APPEND.BIN --iso3 path/to/ps1/POPN3/Image.bin --iso2 path/to/ps1/POPN2/Image.bin --iso1 path/to/ps1/POPN1/POPNMUSIC.BIN --isoanim path/to/ps1/POPNMUSIC_ANIM/POPNMUSIC_ANIM.BIN --isodisney path/to/ps1/POPN_DISNEY_TUNES/POPN_DISNEY_TUNES.BIN > build/log_mod.txt 2>&1
```

- 第 1 引数 = 14 の ISO、第 2 引数 = 13 の ISO（13 は必須）、第 3 引数 = 出力。
- キャッシュは `build/cache/`（sha1 名）。キャッシュが温まっていれば数分〜十数分で完了。
- 出力 ISO は約 12GB（全作品入り）。`build/` の空き容量に注意。
- PCSX2 起動: `pcsx2-qt.exe -fastboot -- <iso>`。キー割り当て: Start = Enter、Select = Backspace、赤 = C、緑左右 = X / V、青左右 = D / F、黄左右 = S / G。

### HostFS 出力（ISO を作らず、フォルダから起動する）

上のコマンドの第 3 引数をフォルダ（例: `build/popn14_hostfs`）にして `--hostfs` を付けます。ほかの引数は同じです。`--hostfs` を付けなければ従来どおり ISO を出力します。

- 出力: `popn14.elf`（パッチ済み ELF）、`MODULES/`、`ICON/`、`IMAGE.DAT`、`SDP.DAT`、`SD/NNNN.{bank,chart,bgm,bin}`（SD.DAT の中身を 1 ファイルずつ、約 3,000 個）、`hostfs_files.tsv`（一覧と曲のジャンル名）。全作品で約 11GB。
- 再ビルドは中身が変わったファイルだけ書き換え、前回の一覧にあって今回ないファイルは消します。
- SD ファイルは、元のセクタ数（2048 バイト単位）以下の大きさなら 1 つだけ差し替えられます（足りない分は 0）。大きくする場合は再ビルドが必要です（読み込む長さは ELF 内の表で決まる）。曲の増減で番号がずれます。
- **PCSX2 の設定**: 設定の Emulation にある「Enable Host Filesystem」を ON（`PCSX2.ini` の `[EmuCore] HostFs = true`）。128MB モード（`[EmuCore/CPU] ExtraMemory = true`）も ISO と同じく必要です。
- **起動**: ディスクを指定せず ELF を起動します（GUI では「Start File」で `popn14.elf` を選ぶ）。`host:` のルートは ELF のあるフォルダです。

```powershell
& pcsx2-qt.exe -elf path/to/popn_daisyugou\build\popn14_hostfs\popn14.elf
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
| popn_pmp2.py / songs_pmp2.py | pop'n music portable 2（PSP + DLC、AC16〜20・`EXTRA_CHARTS` 譜面統合・AES アニメ合成・192×240 ポートレート連結） |
| pgd.py | PSP DLC（`POPDLxxx`）の PGD 復号 |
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
| modmenu.py | ハイスピード 0.1 刻み、自動ハイスピード、mod メニュー（2+4+6+8）、キャラセレクト緑ボタンバージョン切替、FAST/SLOW、判定調整 4ms 等（REPORT 4.26） |
| songs11.py / songs12.py / songs13.py | 11〜13 の曲振り分け |

## 6. 現在の状況（2026-11-27 時点）

- **最新の成功ビルド（2026-11-27 13:25）**: `build/popn14_mod.iso`（12.47 GB、`6,539,593 sectors`、ログ `build/log_mod.txt`）— **全作品フル構成（14〜1 + BEST HITS! + PMP1 + PMP2 + DLC + アニメロ専属 12 曲 + ディズニーチューンズ 14 曲、全 957 曲・バージョン 1〜20 網羅）**で成功済み。
  - 直近の全修正をすべて ISO に反映済み：
    1. `popn_pmp2.py`: 4bpp リニア GIM の `palign` バイト単位修正（`pmp2_an_v6:`、`Ergosphere` 等の煙・音符レイヤー横縞解消）
    2. `popn_pmp.py`: PMP1 キャラアイコン（`CHRICON_R.BIN` `64×64` 内の透明余白）をトリミングしてから `32×32` へフィットするよう修正（アイコン縮小の解消）
    3. `popn8.py`: pop'n 8 公式ネームプレート 1 ページ再パッキング（プレイ画面での名前無表示・紫四角解消）
    4. `ps1char.py`: PS1（1〜6）全 106 エントリの曲⇔担当キャラ全件監査・45 曲以上の誤割当＆p6 TIM 番号ズレ修正（REPORT 4.31）
    5. `popn_anim.py` / `popn_disney.py`: PS1 アニメーションメロディ（`--isoanim`、曲名ベース重複除外で専属 12 曲）・ディズニーチューンズ（`--isodisney`、全 14 曲・DP01 譜面・キープポップ君は始点のみ通常ノーツ変換）取り込み対応（REPORT 4.32）
- 実機（PCSX2）での確認待ち項目:
  1. PMP2 4bpp リニア GIM（`Ergosphere` 等の煙・音符レイヤー）および PMP1 キャラアイコンサイズ
  2. pop'n 8 キャラのプレイ画面ネームプレート表示
  3. PS1（1〜6）の曲⇔担当キャラ一致、および新規追加のアニメロ 12 曲・ディズニーチューンズ 14 曲（`TV ANIME` カテゴリ）の譜面・キー音・BGM・背景・バナー
  4. `J-TEKNO REMIX`・`Over the hill` のキー音・ローリィ縦紫帯解消、pop'n 14 NEW マーク除去＆黒文字化、キャラセレクト 15〜20 ロゴ・1P デフォルト・ランダム右からミミ→ニャミ並び順

## 7. 残りの作業

1. 最新フルビルド（`build/popn14_mod.iso`・931 曲）の PCSX2 実機確認。
2. 5 の一部曲の別アレンジ HYPER/EX の取り込み検討。
3. キー音が一部見つからない曲（11 の 1 曲、10・11 の重複 1 曲、8 の 5 曲）の調査。
4. 6 のアーティスト名のゲーム内画像（#579〜）対応（現在は RemyWiki 表記テキストを描画）。
5. HostFS 出力（`--hostfs`、`build/popn14_hostfs/`）の PCSX2 実機確認（起動・選曲・プレイ・読み込み速度・セーブ）。実装と PC 上の照合は済み（REPORT 10.6）。

## 8. 注意点・はまりどころ

- `charbuild.py` の `PAGE_HDR` は **16 バイト**（`<HHIII`）。20 バイトにすると全テクスチャが 4 バイトずれて縦縞ノイズになる。
- `popn_pmp2.py` の `decode_gim()` における `palign`（16 等）は **バイト単位**（4bpp では 32px 単位）。ピクセル単位で計算すると 4bpp リニア GIM（煙・エフェクト等）が横縞に崩れる。
- `popn8.py` のネームプレートシート `0xe9` は 4 ページ構成のためそのまま移植せず、`char_nameplate_im()` で公式画像を切り出して `build_nameplate_sheets()`（1 ページシート）へ再パックすること。
- `charbuild.py` の `build_anim_entry` は純正 pop'n 14 互換として **ポインタ数 12 本**・`off_a` に 48 バイト終端センチネル `(0xfffe, -1, 0, ...)`・`off_b = 0` を出力すること（`off_a`/`off_b` に `start` を入れるとプレイ画面に紫帯等のゴミオーバーレイが出る）。
- PS1 バンクの先頭 4 バイトはビッグエンディアンの `(sample_base << 4)`。`0x20` 固定にせずヘッダから自動取得すること（`popn5.bank14_from`）。
- PS1 譜面（pop'n 5 `ty==1` / pop'n 6 `ty==3`）の `1 <= v < 32` はキャラモーション指示であり無音ではない。`v == 0` のみ無音に変換すること。
- `pop'n 9` の CS 新曲（`idx=67..98`）は曲テーブルの音量欄が `0`。そのまま `bank14(..., 0)` に渡さず既定音量（106）で補うこと。
- 一覧のジャンル名は **全角** にすること（半角混在で選曲画面のソートがハングする。`genrefont.full()` を通す）。
- キャラセレクト行生成（`proto_stage3.py` `_canon_grid_ids`）では統合 `char_id` で `sorted()` しないこと（2P カラーが先頭に入れ替わる原因）。
- `proto_stage3.py` の ELF 書き換えには `ins_set` ではなく `struct.pack_into('<I', elf, fo(va), word)` を使う。
- Windows 上の PowerShell でログをリダイレクトすると UTF-16LE になる場合があるため、Python から読む際は BOM / エンコーディング（cp932 / utf-16）に注意。
