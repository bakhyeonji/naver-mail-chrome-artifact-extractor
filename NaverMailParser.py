import os
import sqlite3
import csv
import re
import urllib.parse
from datetime import datetime, timedelta, timezone

EVENT = ['login', 'open ndrive', 'attach preview', 'write', 'send', 'reply', 'forward', 'read']


class NaverMailParser(object):
    def __init__(self, chrome_db_path, _output_path):
        self.chrome_db = chrome_db_path
        self.service_name = 'Naver mail (WEB)'
        self.output_file = _output_path
        self.conn = sqlite3.connect(self.chrome_db)
        self._register_regex_function()

    def _register_regex_function(self):
        def regexp(expr, item):
            if item is None:
                return False
            return re.search(expr, item) is not None

        self.conn.create_function("REGEXP", 2, regexp)

    def Parser(self):
        self._get_naver_account()
        self._get_logged_on_time()
        self._get_ndrive_preview_time()
        self._get_write_n_send_time()
        self._get_reply_n_forward_time()
        self._get_read_time()

        self.conn.close()

        return self.output_file

    def _get_naver_account(self):
        cur = self.conn.cursor()

        # Login Data
        query = """
        SELECT date_last_used, signon_realm, username_value
        FROM chrome_logindata
        WHERE signon_realm LIKE '%https://nid.naver.com/%'
        ORDER BY date_last_used ASC
        """
        cur.execute(query)
        login_rows = cur.fetchall()

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in login_rows:
                writer.writerow([row[0], self.service_name, EVENT[0], row[1], row[2], 'chrome_logindata'])

    def _get_logged_on_time(self):
        cur = self.conn.cursor()

        # Login Data
        query = """
        SELECT date_last_used, signon_realm, username_value
        FROM chrome_logindata
        WHERE signon_realm LIKE '%https://nid.naver.com/%'
        ORDER BY date_last_used ASC
        """
        cur.execute(query)
        login_rows = cur.fetchall()

        # History
        query = """
        SELECT visit_time, url, title
        FROM chrome_visit_history
        WHERE title = '네이버 : 로그인'
        ORDER BY visit_time ASC
        """
        cur.execute(query)
        history_rows = cur.fetchall()
        unique_history_rows = set(history_rows)

        # Cookies
        query = """
        SELECT last_access_utc, host_key, name
        FROM chrome_cookies
        WHERE host_key = '.naver.com' AND (name LIKE '%NID_AUT%' OR name LIKE '%NID_SES%')
        ORDER BY last_access_utc ASC
        """
        cur.execute(query)
        ck_rows = cur.fetchall()
        unique_ck_rows = set(ck_rows)

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in login_rows:
                writer.writerow([row[0], self.service_name, EVENT[0], row[1], row[2], 'chrome_logindata'])
            for row in unique_history_rows:
                writer.writerow([row[0], self.service_name, EVENT[0], row[1], row[2], 'chrome_visit_urls'])
            for row in unique_ck_rows:
                writer.writerow([row[0], self.service_name, EVENT[0], row[1], row[2], 'chrome_cookies'])

    def _get_ndrive_preview_time(self):
        cur = self.conn.cursor()

        # History
        query = """
        SELECT visit_time, url, title
        FROM chrome_visit_history
        WHERE url LIKE '%https://mybox.naver.com/mini%'
        ORDER BY visit_time ASC
        """
        cur.execute(query)
        history_rows = cur.fetchall()
        unique_history_rows = set(history_rows)

        # Cache
        query = """
        SELECT date, key, hash, content_type, content_length
        FROM chrome_cache
        WHERE key REGEXP '^.*https://viewer[0-9]+\\.mybox\\.naver\\.com/viewer\\?url=https%3A%2F%2Ffiles\\.mybox\\.naver\\.com.*'
        ORDER BY date ASC
        """
        cur.execute(query)
        cache_rows = cur.fetchall()
        unique_cache_rows = set(cache_rows)

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in unique_history_rows:
                writer.writerow([row[0], self.service_name, EVENT[2], row[1], row[2], 'chrome_visit_urls'])

            for row in unique_cache_rows:
                parsed_url = urllib.parse.urlparse(row[1])
                query_params = urllib.parse.parse_qs(parsed_url.query)
                filename = query_params.get('url', [''])[0].split('?')[0].split('/')[-1]
                timestamp_ms = query_params.get('time', [''])[0]

                writer.writerow([row[0], self.service_name, EVENT[2], row[1], (
                            'file_name:' + filename + ', timestamp_ms:' + self._unix_to_time(
                        int(timestamp_ms)) + ', hash:' + row[2] + ', type/length:' + row[3] + '/' + row[4]),
                                 'chrome_cache'])

    def _get_write_n_send_time(self):
        cur = self.conn.cursor()

        # History
        query = """
        SELECT visit_time, url, title
        FROM chrome_visit_history
        WHERE url REGEXP '^https://mail\\.naver\\.com/v[0-9]*/.*new.*'
        ORDER BY visit_time ASC
        """
        cur.execute(query)
        history_rows = cur.fetchall()
        unique_history_rows = set(history_rows)

        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in unique_history_rows:
                try:
                    param = row[1].split('?')[1]
                    type = param.split('&')[0].split('=')[1]
                    mailSN = param.split('&')[1].split('=')[1]
                except:
                    type = ''
                    mailSN = ''

                if 'done' in row[1]:
                    if type == 'forward':
                        writer.writerow(
                            [row[0], self.service_name, EVENT[6], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                             'chrome_visit_urls'])
                    elif type == 'reply':
                        writer.writerow(
                            [row[0], self.service_name, EVENT[5], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                             'chrome_visit_urls'])
                    else:
                        writer.writerow(
                            [row[0], self.service_name, EVENT[4], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                             'chrome_visit_urls'])
                elif type == 'draft' or type == 'new':
                    writer.writerow(
                        [row[0], self.service_name, EVENT[3], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                         'chrome_visit_urls'])
                elif type == 'forward':
                    writer.writerow(
                        [row[0], self.service_name, EVENT[6], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                         'chrome_visit_urls'])
                elif type == 'reply':
                    writer.writerow(
                        [row[0], self.service_name, EVENT[5], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                         'chrome_visit_urls'])
                else:
                    writer.writerow(
                        [row[0], self.service_name, EVENT[3], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                         'chrome_visit_urls'])

        # Cache
        query = """
        SELECT date, key, hash, content_type, content_length
        FROM chrome_cache
        WHERE key REGEXP '^.*https://mail\\.naver\\.com/builds/v[0-9]*.*'
        ORDER BY date ASC
        """
        cur.execute(query)
        cache_rows = cur.fetchall()
        unique_cache_rows = set(cache_rows)

        # Cache pattern
        write_events_patterns = [
            re.compile(r'es6-shim\.js'),
            re.compile(r'lcslog'),
            re.compile(r'runtime\..*\.js'),
            re.compile(r'vendor.*\.js'),
            re.compile(r'app.*\.js'),
            re.compile(r'jindo\.js'),
            re.compile(r'site-translator.*\.js'),
            re.compile(r'index.*\.css'),
            re.compile(r'nclk_v.*\.js'),
            re.compile(r'clli.*\.js'),
            re.compile(r'wlli.*\.js'),
            re.compile(r'wrtedtr.*\.js'),
            re.compile(r'workseditor.*\.css'),
            re.compile(r'editor_contents_naver.*\.css'),
        ]
        send_events_patterns = [
            re.compile(r'mwdli.*\.js')
        ]

        time_threshold = timedelta(seconds=2)
        previous_time = None

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in unique_cache_rows:
                try:
                    timestamp = datetime.strptime(row[2], '%Y-%m-%dT%H:%M:%S%z')
                except:
                    continue

                if any(pattern.search(row[1]) for pattern in write_events_patterns):
                    if previous_time is None:
                        previous_time = timestamp
                    if timestamp - previous_time <= time_threshold:
                        previous_time = timestamp
                        continue

                    writer.writerow([row[0], self.service_name, EVENT[3], row[1], '', 'chrome_cache'])
                    previous_time = timestamp

                elif any(pattern.search(row[1]) for pattern in send_events_patterns):
                    writer.writerow([row[0], self.service_name, EVENT[4], row[1], '', 'chrome_cache'])
                    previous_time = None

    def _get_reply_n_forward_time(self):
        cur = self.conn.cursor()

        # Cache
        query = """
        SELECT date, key, hash, content_type, content_length
        FROM chrome_cache
        WHERE key REGEXP '^.*https://nam\\.veta\\.naver\\.com/gfp/v[0-9]+\\?u=p_mail_process_ending.*'
        ORDER BY date ASC
        """
        cur.execute(query)
        cache_rows = cur.fetchall()
        unique_cache_rows = set(cache_rows)

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in unique_cache_rows:
                try:
                    query_params = urllib.parse.parse_qs(urllib.parse.urlparse(row[1]).query)
                    c = query_params.get('c', [None])[0]
                    c_params = c.split('?', 1)[1]

                    type = c_params.split('&')[0].split('=')[1]
                    mailSN = c_params.split('&')[1].split('=')[1]

                    if type in ['reply', 'forward']:
                        writer.writerow([row[0], self.service_name, EVENT[EVENT.index(type)], row[1], (
                                    'mailSN:' + mailSN + ', hash:' + row[2] + ', type/length:' + row[3] + '/' + row[4]),
                                         'chrome_cache'])
                except:
                    continue

    def _get_read_time(self):
        cur = self.conn.cursor()

        # History
        query = """
        SELECT visit_time, url, title
        FROM chrome_visit_history
        WHERE url REGEXP '^https://mail\\.naver\\.com/v[0-9]*/read/.*/.*'
        ORDER BY visit_time ASC
        """
        cur.execute(query)
        history_rows = cur.fetchall()
        unique_history_rows = set(history_rows)

        # create csv
        with open(self.output_file, mode='a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=',')

            for row in unique_history_rows:
                mailSN = row[1].rsplit('/', 1)[1]
                writer.writerow([row[0], self.service_name, EVENT[7], row[1], 'title:' + row[2] + ', mailSN:' + mailSN,
                                 'chrome_visit_urls'])

    def _unix_to_time(self, timestamp_ms):
        timestamp_s = timestamp_ms / 1000.0
        dt = datetime.fromtimestamp(timestamp_s, tz=timezone.utc)
        kst = dt.astimezone(timezone(timedelta(hours=9)))
        formatted_time = kst.isoformat()

        return formatted_time
