"""pop'n music 6 (PS1): the songs taken from it.

User rule (2026-11-23): 6's audio is poor, so only songs that exist in no other pop'n release are taken from 6
(REPORT.md 6.8: 11 songs).  Song ids = the record song field = XA index; identified by the title strip
table (GAME.PRG 0x1c72c: id -> POPDATA file of the title strip, #474 + n), checked against the songs' BPMs
on RemyWiki.  Flapper / BONANZA / Shake! (CS songs) by BPM and chart count.
Names: in-game title strips / genre images; artists: RemyWiki.  Levels: RemyWiki's pop'n music 6 CS
ratings (5-button / NORMAL / HYPER / EX; the disc stores 1-10).  Comments: the in-game comment images
(POPDATA #1563, 240x40 after each list name), transcribed.  Banners: the in-game ones (POPDATA #1564 + BANNER[id],
248x120, in their own order); RemyWiki copies in assets/banners6 are not used.
Some songs keep HYPER / EX under another id with its own BGM arrangement (Sazae-san: 37, Abarenbo: 38,
Ska Ska: 35): not imported (one BGM per song).
"""
import genrefont as GF

STAND_IN = 29

# id: (list name, title, artist, origin, levels (5B, N, H, EX; 0 = none))
_SONGS = {
    15: ('カントリー', 'Over the hill', '新谷さなえ', 6, (8, 9, 16, 26)),
    12: ('ジャズボーカル', 'Lucifer', 'Naya～n JR.', 6, (6, 8, 16, 0)),
    8: ('ポップビーツ', 'Sunlight', 'shinpei', 6, (6, 12, 17, 25)),
    6: ('ロックンロール', "I am Rock'n'roll King", "Rock'n'roll King", 6, (8, 9, 21, 0)),
    22: ('サザエサン', 'サザエさん一家', '千沢祐子', 'tv', (2, 8, 16, 27)),
    18: ('スコティッシュ', 'Bubble Bagpipe Hour', 'Original Cedar Pipe Band', 6, (8, 13, 18, 0)),
    23: ('暴れん坊将軍', 'テレビ映画「吉宗評判記 暴れん坊将軍」BGM', '', 'tv', (7, 13, 24, 0)),
    2: ('スカ', 'Ska Ska No.3', '亜熱帯マジ-SKA爆弾', 6, (10, 16, 27, 0)),
    108: ('ストリート', 'Flapper', 'SASEBO BROTHERS', 'cs', (7, 9, 15, 0)),
    99: ('ＵＳハードロック', 'BONANZA', 'ミッキー・マサシ with サンダースクラッチ', 'cs', (12, 12, 21, 0)),
    109: ('パワーフォーク７', 'Shake! -Game Ver.-', '新堂敦士', 'cs', (10, 14, 19, 35)),
}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
LEVELS = {i: v[4] for i, v in _SONGS.items()}
# in-game comments (POPDATA #1563: 240x40 images after each list name; transcribed 2026-11-23)
COMMENT = {
    15: '陽気でのどかなカウボーイサウンドでどこか遠くへ行きたいな。',
    12: 'しっとりとした男性ボーカルが魅力のオルガンジャズ。',
    8: 'ひねくれサウンドがちょっぴりキュートなテクノミュージック。',
    6: '8ビートのリズムだけがロックじゃないぜ。ひと味加えたロックンロール。',
    22: 'TVでお馴染みのあの曲が登場だよ！',
    18: 'スコットランドのバグパイプをモチーフにしたポップン的民族音楽。',
    23: 'TVでお馴染みのあの曲が登場だよ！',
    2: '裏打ちのリズムと豪快なホーンセクションが陽気に響き渡る！',
    108: 'SASEBO BROTHERSからフォーキーなナンバーが届いたよ。メロディアスでカッコ良い！',
    99: 'ミッキー・マサシの新曲はハードロックだ！ぶ厚いコーラスがカッコ良い！！',
    109: 'ついにパワーフォークも第7弾！あの有名シングルを新しいアレンジで！',
}
BAND = {}
# these songs are in no other release (REPORT 6.8): another game's song with the same list name is a
# different song (e.g. pop'n 8 スカ = Cassandra), so the list-name / note-count duplicate checks do not apply
# (Sunlight's NORMAL / HYPER note counts equal another song's)
UNIQUE = True
# in-game banner (POPDATA #1564 + n, 248x120) of each song
BANNER = {109: 1, 108: 3, 2: 4, 6: 12, 8: 16, 99: 21, 12: 24, 15: 30, 18: 36, 22: 44, 23: 46}
SONGS = sorted(_SONGS)
