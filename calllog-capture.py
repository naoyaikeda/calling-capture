import logging
import os
from dotenv import load_dotenv
import argparse
import requests
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
import re
import datetime
import mysql.connector

def main(logger: logging.Logger):

    parser = argparse.ArgumentParser(description='Capture of rooter call log')
    parser.add_argument('--log_level', type=str, choices=['DEBUG', "INFO"], default="DEBUG", help='Log Level')

    args = parser.parse_args()

    log_level = args.log_level

    if log_level == 'DEBUG':
        logger.setLevel(logging.DEBUG)
    elif log_level == 'INFO':
        logger.setLevel(logging.INFO)

    load_dotenv(verbose=True)

    mysql_host = os.getenv('DBHOST')
    mysql_user = os.getenv('DBUSER')
    mysql_password = os.getenv('DBPASSWORD')
    mysql_database = os.getenv('DBNAME')

    logger.info('calllog-capture was started')

    logger.info('Connectiong db')
    cnx = mysql.connector.connect(
        host=mysql_host,
        port=3306,
        user=mysql_user,
        password=mysql_password
    )

    cur = cnx.cursor()

    cur.execute(f"USE `{mysql_database}`")
    logger.info('Connected db')

    rooter_user = os.getenv('ROOTER_USER')
    rooter_password = os.getenv('ROOTER_PASSWORD')
    rooter_endpoint = os.getenv('ROOTER_ENDPOINT')

    logger.debug(f"USER: {rooter_user}")

    response = requests.get(rooter_endpoint, auth=HTTPBasicAuth(rooter_user, rooter_password))
    response.encoding = 'cp932'

    status_code = response.status_code
    logger.debug(f"STATUS_CODE: {status_code}")

    soup = BeautifulSoup(response.text, 'html.parser')
    pre_tag = soup.find('pre')

    container_txt = pre_tag.text

    # print(container_txt)

    lines = container_txt.split('\n')
    skip_lines = lines[3:]

    groups = len(skip_lines) // 6

    items = [skip_lines[i * 6:i * 6 + 6:1] for i in range(groups)]
    format_string = "%a %b %d %H:%M:%S %Y"

    for item in items:
        regex = r'^\s*(\d+)\.\s+([A-Za-z]{3}\s+[A-Za-z]{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4})\s+.*?\s+([A-Za-z]{3}\s+[A-Za-z]{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4})$'
        m = re.match(regex, item[0])
        start_time = None
        end_time = None
        my_station = None
        from_station = None
        if m:
            start_time = datetime.datetime.strptime(m.group(2), format_string)
            end_time = datetime.datetime.strptime(m.group(3),  format_string)
        
        regex = r"\s+([0-9]*)"
        calling = item[1].find("外線発信") > 0
        m = re.match(regex, item[1])
        if m:
            my_station = m.group(1)
        m = re.match(regex, item[3])
        if m:
            from_station = m.group(1)
        
        # SQLクエリ
        query = """
        INSERT INTO calllog (from_station, my_station, calling, start_time, end_time) 
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE 
        end_time = VALUES(end_time);
        """
    
        # データのタプル
        data = (from_station, my_station, calling, start_time, end_time)

        try:
            cur.execute(query, data)
            cnx.commit()
        except mysql.connector.Error as err:
            logger.error(f"Error: {err}")    
    cnx.close()

if __name__=='__main__': 

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__) # 正しくロガーインスタンスを取得

    main(logger)
