from common.utility import utility
from bs4 import BeautifulSoup
import os
import re
import asyncio

class konami_data:
    # ファイルの場所
    _FILE_PATH = './dist/konami'
    # ファイル名
    _FILES = {
        'song_to_label':'song_to_label.json',
        'label_to_songs':'label_to_songs.json',
        'label': 'label.json',
        'last_modified': 'last_modified.txt'
    }
    # データ取得先
    _URLS= {
        'songs':'https://p.eagate.573.jp/game/infinitas/2/music/index.html'
    }
    _NORMAL_MUSIC_LIST = [
        'default',
        'djp',
        'bit',
    ]
    _PACK_MUSIC_LIST = 'pac'
    _PACK_HEADER = '楽曲パック'
    _LEGGENDARIA_MUSIC_LIST = 'leg'
    # LEGGENDARIAがSP/DPの片方にしかない曲は「曲名 (SP LEGGENDARIA)」の形式で記載される
    _LEGGENDARIA_SUFFIX_PATTERN = re.compile(r'^(.*?)\s*\((SP|DP) LEGGENDARIA\)$')
    _NEWSONG_MUSIC_LIST = 'newsong'
    _PACK_PREFIX = 'beatmania IIDX INFINITAS '


    # コンストラクタ
    def __init__(self, logging):
        # Loggingオブジェクトの引き継ぎ
        self._logging = logging
        self._lastmodified_header = utility.init_last_modified(os.path.join(self._FILE_PATH, self._FILES['last_modified']))
        self._labels = []
        self._labels_pack_index = 0
    
    # 曲一覧取得
    async def update(self, textage_data):
        res = await utility.requests_get(self._URLS['songs'], self._lastmodified_header)
        if res.status_code == 200:
            # 200 OKの場合
            # htmlから情報を抽出
            soup = BeautifulSoup(res.read().decode('utf-8'), 'html.parser')
            data = self._html_to_json(soup, textage_data)
            # データを成形
            song_to_label = {}
            label_to_songs = {}
            for id in data.keys():
                id_str = id
                # 解禁種別が取得できなかった曲はスキップ
                if not 'label' in data[id]:
                    self._logging.error('[konami]Label not found: ' + str(id))
                    continue
                label =self._get_label_id(data[id]['label'])
                label_str = label
                in_leggendaria_sp = data[id].get('in_leggendaria_sp', False)
                in_leggendaria_dp = data[id].get('in_leggendaria_dp', False)
                # SP/DPのどちらかにLEGGENDARIAがあればTrue
                in_leggendaria = in_leggendaria_sp or in_leggendaria_dp
                if not id_str in song_to_label:
                    song_to_label[id_str] = {}
                song_to_label[id_str]['label'] = label
                song_to_label[id_str]['in_leggendaria'] = in_leggendaria
                song_to_label[id_str]['in_leggendaria_sp'] = in_leggendaria_sp
                song_to_label[id_str]['in_leggendaria_dp'] = in_leggendaria_dp
                if not label_str in label_to_songs:
                    label_to_songs[label_str] = []
                label_to_songs[label_str].append(
                    {
                        'id': id,
                        'in_leggendaria': in_leggendaria,
                        'in_leggendaria_sp': in_leggendaria_sp,
                        'in_leggendaria_dp': in_leggendaria_dp
                    }
                )
            # ファイルへ保存
            await asyncio.gather(
                utility.save_to_file(song_to_label , os.path.join(self._FILE_PATH, self._FILES['song_to_label'])),
                utility.save_to_file(label_to_songs, os.path.join(self._FILE_PATH, self._FILES['label_to_songs'])),
                utility.save_to_file(self._labels, os.path.join(self._FILE_PATH, self._FILES['label']))
            )
            utility.update_last_modified(os.path.join(self._FILE_PATH, self._FILES['last_modified']))
            self._logging.info('Success in loading konami.')
        elif res.status_code == 304:
            # 304 Not Modifiedの場合
            self._logging.info('konami was not modified.')
        else:
            # その他の場合
            self._logging.error('Failed to fetch konami.')

    # HTMLから曲情報を抽出する
    def _html_to_json(self, html, textage_data):
        music_list_divs = html.find_all('div', id='music-list')
        result = {}
        newsong_divs = []
        for music_list_div in music_list_divs:
            # 解禁種別を取得
            label = self._get_label(music_list_div)
            if label:
                if label == self._NEWSONG_MUSIC_LIST:
                    # 新規追加曲はラベルの並び順を崩さないよう最後に処理
                    newsong_divs.append(music_list_div)
                elif label == self._PACK_MUSIC_LIST:
                    # パック解禁の場合
                    elements = music_list_div.find_all(['div', 'table'])
                    label = ''
                    for element in elements:
                        if element.name == 'div':
                            label = element.find('strong').get_text(strip=True)
                            label = label.replace(self._PACK_PREFIX, '')
                        elif element.name == 'table':
                            songs = self._table_to_music_id_list(element, textage_data)
                            for id in songs:
                                if not id in result:
                                    result[id] = {}
                                self._register_label(label, True)
                                result[id]['label'] = label
                elif label == self._LEGGENDARIA_MUSIC_LIST:
                    # LEGGENDARIAの場合
                    for title in self._table_to_title_list(music_list_div.find('table')):
                        # 「(SP LEGGENDARIA)」「(DP LEGGENDARIA)」の記載がなければSP/DP両方に存在する
                        match = self._LEGGENDARIA_SUFFIX_PATTERN.match(title)
                        if match:
                            title = match.group(1)
                            in_sp = match.group(2) == 'SP'
                            in_dp = match.group(2) == 'DP'
                        else:
                            in_sp = True
                            in_dp = True
                        id = self._title_to_music_id(title, textage_data)
                        if not id in result:
                            result[id] = {}
                        result[id]['in_leggendaria_sp'] = result[id].get('in_leggendaria_sp', False) or in_sp
                        result[id]['in_leggendaria_dp'] = result[id].get('in_leggendaria_dp', False) or in_dp
                else:
                    # その他の場合
                    songs = self._table_to_music_id_list(music_list_div.find('table'), textage_data)
                    for id in songs:
                        if not id in result:
                            result[id] = {}
                        self._register_label(label, False)
                        result[id]['label'] = label
        # 新規追加曲の場合(他の一覧に未掲載の曲があるため、見出しに記載された解禁種別で登録)
        for music_list_div in newsong_divs:
            elements = music_list_div.find_all(['div', 'table'])
            label = ''
            for element in elements:
                if element.name == 'div':
                    # 見出しは「<strong>日付追加</strong> 解禁種別」の形式
                    label = ''.join(element.find_all(string=True, recursive=False)).strip()
                    label = label.replace(self._PACK_PREFIX, '')
                elif element.name == 'table' and label:
                    songs = self._table_to_music_id_list(element, textage_data)
                    for id in songs:
                        if not id in result:
                            result[id] = {}
                        if 'label' in result[id]:
                            continue
                        # 既存にない解禁種別は楽曲パックとして登録
                        self._register_label(label, True)
                        result[id]['label'] = label
        return result
        
    # music-listのdivから解禁種別を取得する
    def _get_label(self, music_list_div):
        # newsong
        if music_list_div.find('div', id=self._NEWSONG_MUSIC_LIST):
            return self._NEWSONG_MUSIC_LIST
        # normal
        for label in self._NORMAL_MUSIC_LIST:
            cat_div = music_list_div.find('div', id=label)
            if cat_div:
                label_name = cat_div.find('strong').get_text(strip=True)
                return label_name
        # pack(パックごとのidは付いていないものがあるため、欄の見出しで判定)
        header = music_list_div.find('div', class_='cat')
        if header and header.find('strong') and header.find('strong').get_text(strip=True) == self._PACK_HEADER:
            return self._PACK_MUSIC_LIST
        # leg
        leg = music_list_div.find('div', id=self._LEGGENDARIA_MUSIC_LIST)
        if leg:
            return self._LEGGENDARIA_MUSIC_LIST
        return None

    # ラベルを登録する
    def _register_label(self, label, is_pack):
        if not label in self._labels:
            self._labels.insert(self._labels_pack_index, label)
            if not is_pack:
                self._labels_pack_index += 1

    # ラベル名からラベルidを取得する
    def _get_label_id(self, label):
        return self._labels.index(label)

    
    # tableから曲のIDを抽出する
    def _table_to_music_id_list(self, table, textage_data):
        return [self._title_to_music_id(title, textage_data) for title in self._table_to_title_list(table)]

    # tableから曲名を抽出する
    def _table_to_title_list(self, table):
        result = []
        for row in table.find_all('tr'):
            cols = row.find_all('td')
            if len(cols) == 2:
                result.append(cols[0].get_text(strip=True))
        return result

    # 曲名から曲のIDを取得する(INFINITASのデータのため、同名曲はINF収録の曲を優先する)
    def _title_to_music_id(self, title, textage_data):
        id = textage_data.get_song_id(title, prefer_inf=True)
        if id == -1:
            self._logging.error('[konami]:'+ title)
        return id