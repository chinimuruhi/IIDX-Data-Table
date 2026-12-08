import re
import os
from common.utility import utility
from common.manualdata_loader import manualdata_loader
import asyncio
import json
from logging import getLogger
import html

class textage_data:
    # ファイルの場所
    _FILE_PATH = './dist/textage'
    # ファイル名
    _FILES = {
        'reverse-normalized-title': 'reverse-normalized-title.json',
        'reverse-normalized-title-inf': 'reverse-normalized-title_inf.json',
        'normalized-title': 'normalized-title.json',
        'title': 'title.json',
        'reverse-textage-tag': 'reverse-textage-tag.json',
        'textage-tag': 'textage-tag.json',
        'last_modified': 'last_modified.txt',
        'song-info':'song-info.json',
        'song-info-gz':'song-info.json.gz',
        'chart-info':'chart-info.json',
        'chart-info-gz':'chart-info.json.gz',
        'version': 'version.json',
        'all':'all.json',
        'all-gz':'all.json.gz'
    }
    # titletbl/actblから生成し、初期化時に読み込むファイル
    _TITLETBL_FILES = [
        'reverse-normalized-title',
        'reverse-normalized-title-inf',
        'reverse-textage-tag',
        'all',
        'normalized-title',
        'title',
        'textage-tag',
        'song-info',
        'chart-info'
    ]
    # データ取得先
    _URLS={
        'titletbl': 'https://textage.cc/score/titletbl.js',
        'scrlist': 'https://textage.cc/score/scrlist.js',
        'datatbl': 'https://textage.cc/score/datatbl.js',
        'actbl': 'https://textage.cc/score/actbl.js'
    }
    # データ抽出のためのパターン
    _PATTERN_TBL = re.compile(r'tbl=((\[|{)(.|\s)*?(\]|}));')
    _PATTERN_TITLETBL_COMMENT = [
        re.compile(r"//'.*?\n"),
        re.compile(r'<br>'),
        re.compile(r'\t'),
        re.compile(r'<span.*?>'),
        re.compile(r'<\\/span>'),
        re.compile(r'<div.*?>'),
        re.compile(r'<\\/div>'),
        re.compile(r'\.fontcolor\(.*?\)')
    ]
    _PATTERN_OTHERTBL_COMMENT = [
        re.compile(r'//.*?\n'),
    ]
    _REPLACE_TITLETBL = [
        [re.compile(r'/\*.*?\*/'), ''],
        [re.compile(r':\[SS,'), ':[-1,'],
        [re.compile(r"'(.*?)'(.*?):(.*?)\[(.*?)\]"), r'"\1":[\4]'],
    ]
    _REPLACE_ACTBL = [
        [re.compile(r'A'), '10'],
        [re.compile(r'B'), '11'],
        [re.compile(r'C'), '12'],
        [re.compile(r'D'), '13'],
        [re.compile(r'E'), '14'],
        [re.compile(r'F'), '15'],
        [re.compile(r"'(.*?)'(.*?):(.*?)\[(.*?)\]"), r'"\1":[\4]'],
        # 不正な配列の一時対応
        [re.compile(r'"inyreyes":\[,'), '"inyreyes":[2,'],
        [re.compile(r'"its_mrcl":\[,'), '"its_mrcl":[2,']
    ]
    _REPLACE_OTHERTBL = [
        [re.compile(r"'(.*?)'(.*?):(.*?)\[(.*?)\]"), r'"\1":[\4]'],
        [re.compile(r',(\s*[}\]])'), r'\1']
    ]
    _BPM_SPLIT = '～'
    _TITLE_REPLACE_LIST = [
        ['デラむぅのでらっくす☆どり～む☆', 'デラむぅのでらっくす☆どり～むぅ'],
    ]

    # コンストラクタ
    def __init__(self, logging):
        # Loggingオブジェクトの引き継ぎ
        self._logging = logging
        self._isupdated = False
        self._lastmodified_header = utility.init_last_modified(os.path.join(self._FILE_PATH, self._FILES['last_modified']))
    
    # 初期化（非同期処理のためコンストラクタから分離）
    async def init(self):
        await self._init_titletbl()

    # titletbl空のデータ取得
    async def _init_titletbl(self):
        self._logging.debug('init titletbl')
        # 読み込むファイルが1つでも存在しない場合は、全曲を再処理するためにtitletbl/actblを強制的に再取得する
        missing_files = [self._FILES[name] for name in self._TITLETBL_FILES if not os.path.exists(os.path.join(self._FILE_PATH, self._FILES[name]))]
        if missing_files:
            self._logging.info(', '.join(missing_files) + ' is not found. Force fetching titletbl and actbl.')
            titletbl_header = {}
        else:
            titletbl_header = self._lastmodified_header
        # ファイル読み込みとfetch
        results = await asyncio.gather(
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['reverse-normalized-title'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['reverse-textage-tag'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['all'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['normalized-title'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['title'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['textage-tag'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['song-info'])),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['chart-info'])),
            utility.requests_get(self._URLS['titletbl'], headers=dict(titletbl_header)),
            utility.requests_get(self._URLS['actbl'], headers=dict(titletbl_header)),
            utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['reverse-normalized-title-inf']))
        )
        # AC収録を優先した曲名逆引き
        self._reversed_normalized_title_dict = results[0]
        # INF収録を優先した曲名逆引き
        self._reversed_normalized_title_inf_dict = results[10]
        self._reverse_textage_tag_dict = results[1]
        self._all_dict = results[2]
        self._normalized_title_dict = results[3]
        self._title_dict = results[4]
        self._textage_tag_dict = results[5]
        self._song_info_dict = results[6]
        self._chart_info_dict = results[7]
        titletbl_res = results[8]
        actbl_res = results[9]
        # AC/INF収録情報を取得する
        if actbl_res.status_code == 200:
            # 200 OKの場合
            actblRaw = self._res_to_json(actbl_res, self._PATTERN_TBL, self._PATTERN_OTHERTBL_COMMENT, self._REPLACE_ACTBL)
            if actblRaw:
                self._logging.info('Success in loading actbl.')
                self._isupdated = True
            else:
                self._logging.error('Faild to find JSON from actbl.')
        elif actbl_res.status_code == 304:
            # 304 Not Modifiedの場合
            actblRaw = None
            self._logging.info('actbl was not modified.')
        else:
            # その他の場合
            actblRaw = None
            self._logging.error('Failed to fetch actbl.')
            self._logging.error(actbl_res.status_code)
            self._logging.error(actbl_res.text)

        # titletblのフェッチ結果に応じて登録処理を分ける
        if titletbl_res.status_code == 200:
            # 200 OKの場合
            tblRaw = self._res_to_json(titletbl_res, self._PATTERN_TBL, self._PATTERN_TITLETBL_COMMENT, self._REPLACE_TITLETBL)
            if tblRaw:
                self._isupdated = True
                # JSONの取得に成功したらデータを成形
                for key in tblRaw.keys():
                    # バージョンの取得（CSonlyを-1, 1stを0, Subを1にするよう変更）
                    if tblRaw[key][0] == -1:
                        version = 1
                    elif tblRaw[key][0] == 0:
                        version = -1
                    elif tblRaw[key][0] == 1:
                        version = 0
                    else:
                        version = tblRaw[key][0]
                    # その他情報の取得
                    genre = tblRaw[key][3]
                    artist = tblRaw[key][4]
                    # サブタイトルを持つ場合は結合
                    if len(tblRaw[key]) >= 7:
                        title = tblRaw[key][5] + tblRaw[key][6]
                    else:
                        title = tblRaw[key][5]
                    # ミスがあるタイトルの置換
                    for title_replace in self._TITLE_REPLACE_LIST:
                        if title == title_replace[0]:
                            title = title_replace[1]
                            break
                    # タイトルの特殊文字置き換え
                    normalized_title = manualdata_loader.normalize_title(title)
                    # IDの決定
                    if key in self._reverse_textage_tag_dict:
                        # 既にID決定済みであれば引き続き使用する
                        id = self._reverse_textage_tag_dict[key]
                    else:
                        # ID未決定であればtextageのIDを使用する
                        id = tblRaw[key][1]
                        # IDが重複した場合に別のIDを割り当てる
                        while str(id) in self._textage_tag_dict.keys():
                            id += 100000
                    id_str = str(id)
                    # actblをフェッチしている場合はフェッチ結果からデータを抽出する
                    if actblRaw:
                        # actblに存在しないデータならばスキップ
                        if not key in actblRaw:
                            self._logging.debug(key +  ' is not found in actbl')
                            continue
                        in_ac = bool(actblRaw[key][0] & 1)
                        in_inf = bool(actblRaw[key][0] & 2)
                        level = {
                            'sp': [0]*5,
                            'dp': [0]*5
                        }
                        for i in range(5):
                            level['sp'][i] = actblRaw[key][i * 2 + 3]
                            level['dp'][i] = actblRaw[key][i * 2 + 13]
                    else:
                        if not id_str in self._chart_info_dict:
                            self._logging.debug(key +  ' is not found in actbl.')
                            continue
                        in_ac = self._chart_info_dict[id_str]['in_ac']
                        in_inf = self._chart_info_dict[id_str]['in_inf']
                        level = self._chart_info_dict[id_str]['level']
                    if '†LEGGENDARIA' in title:
                        self._logging.debug(key + ' is leggendaria.')
                        # †LEGGENDARIA用の曲情報はスキップする
                        continue
                    else:
                        # 曲名が衝突する場合、ACやINFに収録されている方を優先する
                        # (AC優先/INF優先の逆引きをそれぞれ更新し、どちらでも採用されなかった場合のみスキップする)
                        title_key = self._encodeNormalizedTitleKey(normalized_title)
                        adopted_ac = self._register_reverse_title(self._reversed_normalized_title_dict, title_key, id, key, in_ac, in_inf, prefer_inf=False)
                        adopted_inf = self._register_reverse_title(self._reversed_normalized_title_inf_dict, title_key, id, key, in_ac, in_inf, prefer_inf=True)
                        if not adopted_ac and not adopted_inf:
                            continue
                        # その他データを成形して保持
                        self._reverse_textage_tag_dict[key] = id
                        self._normalized_title_dict[id_str] = normalized_title
                        self._title_dict[id_str] = title
                        self._textage_tag_dict[id_str] = key
                        if not id_str in self._song_info_dict:
                            self._song_info_dict[id_str] = {}
                        self._song_info_dict[id_str]['version'] = version
                        self._song_info_dict[id_str]['genre'] = genre
                        self._song_info_dict[id_str]['artist'] = artist
                        if not id_str in self._chart_info_dict:
                            self._chart_info_dict[id_str] = {}
                        self._chart_info_dict[id_str]['in_ac'] = in_ac
                        self._chart_info_dict[id_str]['in_ac'] = in_ac
                        self._chart_info_dict[id_str]['in_inf'] = in_inf
                        self._chart_info_dict[id_str]['level'] = level
                        if not id_str in self._all_dict:
                            self._all_dict[id_str] = {}
                        self._all_dict[id_str]['title'] = title
                        self._all_dict[id_str]['normalized_title'] = normalized_title
                        self._all_dict[id_str]['textage_tag'] = key
                        self._all_dict[id_str]['version'] = version
                        self._all_dict[id_str]['genre'] = genre
                        self._all_dict[id_str]['artist'] = artist
                        self._all_dict[id_str]['in_ac'] = in_ac
                        self._all_dict[id_str]['in_inf'] = in_inf
                        self._all_dict[id_str]['level'] = level
                self._logging.info('Success in loading titletbl.')
                return
            else:
                # レスポンスからJSONを取り出せない場合
                self._logging.error('Faild to find JSON from titletbl.')
        elif titletbl_res.status_code == 304:
            # 304 Not Modifiedの場合
            self._logging.info('Titletbl was not modified.')
        else:
            # その他の場合
            self._logging.error('Failed to fetch titletbl.')
        # titletblはフェッチ出来なかったがacttblフェッチした場合の処理
        if actblRaw:
            for key in self._reverse_textage_tag_dict.keys():
                # actblに存在しないデータならばスキップ
                if not key in actblRaw:
                    self._logging.debug(key +  'is not found in actbl')
                    continue
                in_ac = bool(actblRaw[key][0] & 1)
                in_inf = bool(actblRaw[key][0] & 2)
                level = {
                    'sp': [0] * 5,
                    'dp': [0]* 5 
                }
                for i in range(5):
                    level['sp'][i] = actblRaw[key][i * 2 + 3]
                    level['dp'][i] = actblRaw[key][i * 2 + 13]
                id = self._reverse_textage_tag_dict[key]
                id_str = str(id)
                if not id_str in self._chart_info_dict:
                    self._chart_info_dict[id_str] = {}
                self._chart_info_dict[id_str]['in_ac'] = in_ac
                self._chart_info_dict[id_str]['in_ac'] = in_ac
                self._chart_info_dict[id_str]['in_inf'] = in_inf
                self._chart_info_dict[id_str]['level'] = level
                if not id in self._all_dict:
                    self._all_dict[id_str] = {}
                self._all_dict[id_str]['in_ac'] = in_ac
                self._all_dict[id_str]['in_inf'] = in_inf
                self._all_dict[id_str]['level'] = level

    # scrlistの取得
    async def _fetch_scrlist(self):
        self._logging.debug('init scrtbl')
        res = await utility.requests_get(self._URLS['scrlist'], headers=self._lastmodified_header)
        if res.status_code == 200:
            # 200 OKの場合
            tblRaw = self._res_to_json(res, self._PATTERN_TBL, self._PATTERN_OTHERTBL_COMMENT,self._REPLACE_OTHERTBL)
            if tblRaw:
                self._isupdated = True
                tblRaw[0] = tblRaw[1]
                tblRaw[1] = 'substream'
                self._version = tblRaw
                self._logging.info('Success in loading scrlist.')
                return
        elif res.status_code == 304:
            # 304 Not Modifiedの場合
            self._logging.info('Scrtbl was not modified.')
        else:
            # その他の場合
            self._logging.error('Failed to fetch scrtbl.')
        self._version = await utility.load_from_file(os.path.join(self._FILE_PATH, self._FILES['version']))

    # datatblの取得
    async def _fetch_datatbl(self):
        self._logging.debug('init datatbl')
        res = await utility.requests_get(self._URLS['datatbl'], headers=self._lastmodified_header)
        if res.status_code == 200:
            # 200 OKの場合
            tblRaw = self._res_to_json(res, self._PATTERN_TBL, self._PATTERN_OTHERTBL_COMMENT, self._REPLACE_OTHERTBL)
            if tblRaw:
                self._isupdated = True
                # JSONの取得に成功したらデータを成形
                for key in tblRaw.keys():
                    # titletblに存在しないtagならばスキップ
                    if not key in self._reverse_textage_tag_dict:
                        continue
                    id = self._reverse_textage_tag_dict[key]
                    id_str = str(id)
                    # BPMを取得
                    bpm = tblRaw[key][11]
                    if self._BPM_SPLIT in bpm:
                        bpms = bpm.split(self._BPM_SPLIT)
                        bpm = [ int(bpms[0]), int(bpms[1]) ]
                    else:
                        bpm = int(bpm)
                    bpm = manualdata_loader.get_bpm(id, bpm)
                    # ノーツ数を取得
                    notes = {
                        'sp': [0] * 5,
                        'dp': [0]* 5 
                    }
                    for i in range(5):
                        notes['sp'][i] = tblRaw[key][i + 1]
                        notes['dp'][i] = tblRaw[key][i + 6]
                    self._chart_info_dict[id_str]['bpm'] = bpm
                    self._chart_info_dict[id_str]['notes'] = notes
                    self._all_dict[id_str]['bpm'] = bpm
                    self._all_dict[id_str]['notes'] = notes
                self._logging.info('Success in loading datatbl.')
        elif res.status_code == 304:
            # 304 Not Modifiedの場合
            self._logging.info('Datatbl was not modified.')
        else:
            # その他の場合
            self._logging.error('Failed to fetch datatbl.')

    # レスポンス(Javascript)からデータを抽出
    def _res_to_json(self, res, tbl_pattern, comment_pattern, replace_list):
        # JSONとなっているテーブルを抽出
        text = res.read().decode('cp932')
        match = tbl_pattern.findall(text)
        text = html.unescape(match[0][0])
        # レスポンスからJSONとして抽出
        # コメント等余計なものを置き換え
        for pattern in comment_pattern:
            text = pattern.sub('', text)
        # 置き換えリストの文字を置き換え
        for r in replace_list:
            text = r[0].sub(r[1], text)
        result = json.loads(text)
        # ダミーがある場合は削除
        if '__dmy__' in result:
            del result['__dmy__']
        return result
        #except Exception as e:
        #    self._logging.error('Faild to find JSON from response.')
        #    self._logging.error(str(e))
        #    return {}
    
    # 情報のアップデート
    async def update(self):
        await asyncio.gather(
            self._fetch_scrlist(),
            self._fetch_datatbl()
        )
        # ファイルに保存
        await asyncio.gather(
            utility.save_to_file(self._reversed_normalized_title_dict, os.path.join(self._FILE_PATH, self._FILES['reverse-normalized-title'])),
            utility.save_to_file(self._reversed_normalized_title_inf_dict, os.path.join(self._FILE_PATH, self._FILES['reverse-normalized-title-inf'])),
            utility.save_to_file(self._reverse_textage_tag_dict, os.path.join(self._FILE_PATH, self._FILES['reverse-textage-tag'])),
            utility.save_to_file(self._normalized_title_dict, os.path.join(self._FILE_PATH, self._FILES['normalized-title'])),
            utility.save_to_file(self._title_dict, os.path.join(self._FILE_PATH, self._FILES['title'])),
            utility.save_to_file(self._textage_tag_dict, os.path.join(self._FILE_PATH, self._FILES['textage-tag'])),
            utility.save_to_file(self._song_info_dict, os.path.join(self._FILE_PATH, self._FILES['song-info'])),
            utility.save_to_file_gz(self._song_info_dict, os.path.join(self._FILE_PATH, self._FILES['song-info-gz'])),
            utility.save_to_file(self._chart_info_dict, os.path.join(self._FILE_PATH, self._FILES['chart-info'])),
            utility.save_to_file_gz(self._chart_info_dict, os.path.join(self._FILE_PATH, self._FILES['chart-info-gz'])),
            utility.save_to_file(self._version, os.path.join(self._FILE_PATH, self._FILES['version'])),
            utility.save_to_file(self._all_dict, os.path.join(self._FILE_PATH, self._FILES['all'])),
            utility.save_to_file_gz(self._all_dict, os.path.join(self._FILE_PATH, self._FILES['all-gz']))
        )
        if self._isupdated:
            utility.update_last_modified(os.path.join(self._FILE_PATH, self._FILES['last_modified']))
        else:
            self._logging.info('No Change.')

    # 曲名逆引きへの登録（曲名が衝突する場合は優先度で判定する）
    # prefer_inf=FalseはAC収録を優先、prefer_inf=TrueはINF収録を優先する
    # 戻り値: 逆引きに採用された場合True
    def _register_reverse_title(self, reverse_dict, title_key, id, key, in_ac, in_inf, prefer_inf):
        if not title_key in reverse_dict or reverse_dict[title_key] == id:
            reverse_dict[title_key] = id
            return True
        other_id = reverse_dict[title_key]
        other_id_str = str(other_id)
        other_key = self._textage_tag_dict.get(other_id_str, other_id_str)
        other_info = self._chart_info_dict.get(other_id_str, {})
        the_priority = self._get_title_priority(in_ac, in_inf, prefer_inf)
        other_priority = self._get_title_priority(other_info.get('in_ac', False), other_info.get('in_inf', False), prefer_inf)
        # 優先度比較（優先度が同じ場合はidが大きい方を優先）
        if the_priority > other_priority or (the_priority == other_priority and id > other_id):
            reverse_dict[title_key] = id
            self._logging.debug(other_key + ' is same title with ' + key)
            return True
        self._logging.debug(key + ' is same title with ' + other_key)
        return False

    # 曲名衝突時の優先度
    @staticmethod
    def _get_title_priority(in_ac, in_inf, prefer_inf):
        if prefer_inf:
            return (2 if in_inf else 0) + (1 if in_ac else 0)
        return (2 if in_ac else 0) + (1 if in_inf else 0)

    # 曲名からidを取得する
    # prefer_inf=Trueの場合、同名曲はINFINITAS収録の曲を優先する（デフォルトはAC収録の曲を優先）
    def get_song_id(self, title, prefer_inf=False):
        title = manualdata_loader.normalize_title(title)
        ascii_title = self._encodeNormalizedTitleKey(title)
        if prefer_inf and ascii_title in self._reversed_normalized_title_inf_dict:
            return self._reversed_normalized_title_inf_dict[ascii_title]
        if ascii_title in self._reversed_normalized_title_dict:
            return self._reversed_normalized_title_dict[ascii_title]
        else:
            self._logging.error(title + '(' + ascii_title + ')' + ' is not found.')
            return -1
    
    # textageのtagからidを取得する
    def get_song_id_by_textage_tag(self, tag):
        if tag in self._reverse_textage_tag_dict:
            return self._reverse_textage_tag_dict[tag]
        return -1

    # 指定した曲名の曲が存在するか確認
    def is_contain_song(self, title):
        title = manualdata_loader.normalize_title(title)
        ascii_title = self._encodeNormalizedTitleKey(title)
        return ascii_title in self._reversed_normalized_title_dict

    # normalized_title(key)のエンコード
    def _encodeNormalizedTitleKey(self, normalized_title):
        normalized_title = normalized_title.encode('unicode_escape').decode('ascii')
        return re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: '\\u00' + m.group(1), normalized_title)
