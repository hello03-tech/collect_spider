# coding=utf-8
import argparse
import json
import os
import sys
from typing import List, Optional
from loguru import logger

from dy_apis.douyin_api import DouyinAPI
from utils.common_util import init
from utils.data_util import handle_work_info, download_work, save_to_json, save_to_xlsx


class Data_Spider():
    def __init__(self):
        self.douyin_apis = DouyinAPI()

    def spider_work(self, auth, work_url: str, proxies=None):
        """
        爬取一个作品的信息
        :param auth : 用户认证信息
        :param work_url: 作品链接
        :return:
        """
        res_json = self.douyin_apis.get_work_info(auth, work_url)
        data = res_json['aweme_detail']

        work_info = handle_work_info(data)
        logger.info(f'爬取作品信息 {work_url}')
        return work_info

    def spider_some_work(self, auth, works: list, base_path: dict, save_choice: str, excel_name: str = '', proxies=None):
        """
        爬取一些作品的信息
        :param auth: 用户认证信息
        :param works: 作品链接列表
        :param base_path: 保存路径
        :param save_choice: 保存方式 all: 保存所有的信息, media: 保存视频和图片（media-video只下载视频, media-image只下载图片，media都下载）, json: 保存到json（excel 为兼容旧参数）
        :param excel_name: 保存文件名
        :return:
        """
        if excel_name == '':
            raise ValueError('excel_name 不能为空')
        work_list = []
        for work_url in works:
            work_info = self.spider_work(auth, work_url)
            work_list.append(work_info)
        for work_info in work_list:
            if save_choice == 'all' or 'media' in save_choice:
                download_work(work_info, base_path['media'], save_choice)
        if save_choice == 'all' or save_choice in ('excel', 'json') or 'media' in save_choice:
            output_dir = base_path.get('json') or base_path['excel']
            file_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.json'))
            save_to_json(work_list, file_path)
            if save_choice in ('all', 'excel'):
                xlsx_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.xlsx'))
                save_to_xlsx(work_list, xlsx_path)


    def spider_user_all_work(self, auth, user_url: str, base_path: dict, save_choice: str, excel_name: str = '', proxies=None):
        """
        爬取一个用户的所有作品
        :param auth: 用户认证信息
        :param user_url: 用户链接
        :param base_path: 保存路径
        :param save_choice: 保存方式 all: 保存所有的信息, media: 保存视频和图片（media-video只下载视频, media-image只下载图片，media都下载）, json: 保存到json（excel 为兼容旧参数）
        :param excel_name: 保存文件名
        :param proxies: 代理
        :return:
        """
        user_info = self.douyin_apis.get_user_info(auth, user_url)
        work_list = self.douyin_apis.get_user_all_work_info(auth, user_url)
        work_info_list = []
        logger.info(f'用户 {user_url} 作品数量: {len(work_list)}')
        if (save_choice == 'all' or save_choice in ('excel', 'json') or 'media' in save_choice) and excel_name == '':
            excel_name = user_url.split('/')[-1].split('?')[0]

        for work_info in work_list:
            work_info['author'].update(user_info['user'])
            work_info = handle_work_info(work_info)
            work_info_list.append(work_info)
            logger.info(f'爬取作品信息 {work_info["work_url"]}')
            if save_choice == 'all' or 'media' in save_choice:
                download_work(work_info, base_path['media'], save_choice)
        if save_choice == 'all' or save_choice in ('excel', 'json') or 'media' in save_choice:
            output_dir = base_path.get('json') or base_path['excel']
            file_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.json'))
            save_to_json(work_info_list, file_path)
            if save_choice in ('all', 'excel'):
                xlsx_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.xlsx'))
                save_to_xlsx(work_info_list, xlsx_path)

    def spider_some_search_work(self, auth, query: str, require_num: int, base_path: dict, save_choice: str,  sort_type: str, publish_time: str, filter_duration="", search_range="", content_type="",   excel_name: str = '', proxies=None):
        """
            :param auth: DouyinAuth object.
            :param query: 搜索关键字.
            :param require_num: 搜索结果数量.
            :param base_path: 保存路径.
            :param save_choice: 保存方式 all: 保存所有的信息, media: 保存视频和图片（media-video只下载视频, media-image只下载图片，media都下载）, json: 保存到json（excel 为兼容旧参数）
            :param sort_type: 排序方式 0 综合排序, 1 最多点赞, 2 最新发布.
            :param publish_time: 发布时间 0 不限, 1 一天内, 7 一周内, 180 半年内.
            :param filter_duration: 视频时长 空字符串 不限, 0-1 一分钟内, 1-5 1-5分钟内, 5-10000 5分钟以上
            :param search_range: 搜索范围 0 不限, 1 最近看过, 2 还未看过, 3 关注的人
            :param content_type: 内容形式 0 不限, 1 视频, 2 图文
            :param excel_name: 保存文件名
        """
        work_info_list = []
        logger.info(f"开始搜索关键词：{query}")  # 新增日志
        work_list = self.douyin_apis.search_some_general_work(auth, query, require_num, sort_type, publish_time, filter_duration, search_range, content_type)
        logger.info(f'搜索关键词 {query} 作品数量: {len(work_list)}')
        if (save_choice == 'all' or save_choice in ('excel', 'json') or 'media' in save_choice) and excel_name == '':
            excel_name = query
        for work_info in work_list:
            if not isinstance(work_info, dict) or "aweme_info" not in work_info:
                # 搜索结果里可能混入「相关搜索词/话题/音乐」等卡片，跳过非作品数据
                continue
            logger.info(json.dumps(work_info, ensure_ascii=False))
            logger.info(f'爬取作品信息 https://www.douyin.com/video/{work_info["aweme_info"]["aweme_id"]}')
            work_info = handle_work_info(work_info["aweme_info"])
            work_info_list.append(work_info)
            if save_choice == 'all' or 'media' in save_choice:
                download_work(work_info, base_path['media'], save_choice)
        if save_choice == 'all' or save_choice in ('excel', 'json') or 'media' in save_choice:
            output_dir = base_path.get('json') or base_path['excel']
            file_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.json'))
            save_to_json(work_info_list, file_path)
            if save_choice in ('all', 'excel'):
                xlsx_path = os.path.abspath(os.path.join(output_dir, f'{excel_name}.xlsx'))
                save_to_xlsx(work_info_list, xlsx_path)

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DouYin_Spider CLI")

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--user-url", default="", help="douyin user home url (crawl all works)")
    mode_group.add_argument("--work-urls", default="", help="comma-separated work urls (crawl these works)")

    parser.add_argument("-q", "--query", default="视觉UI", help="search keyword (search mode)")
    parser.add_argument("-n", "--count", type=int, default=20, help="number of works to crawl (search mode)")
    parser.add_argument("--sort-type", default="0", help="0综合 1最多赞 2最新 (search mode)")
    parser.add_argument("--publish-time", default="0", help="0不限 1一天内 7一周内 180半年内 (search mode)")
    parser.add_argument("--filter-duration", default="", help="''不限, 0-1, 1-5, 5-10000 (search mode)")
    parser.add_argument("--search-range", default="0", help="0不限 1最近看过 2还未看过 3关注的人 (search mode)")
    parser.add_argument("--content-type", default="0", help="0不限 1视频 2图文 (search mode)")
    parser.add_argument("--save", default="json", help="output mode: json/excel/all/media/media-video/media-image")
    parser.add_argument("--output-name", default="", help="output file name prefix")
    parser.add_argument("--workers", type=int, default=4, help="reserved (kept for runner script compatibility)")

    return parser


def _default_output_name(prefix: str) -> str:
    from datetime import datetime

    safe_prefix = (prefix or "douyin").replace("/", "_").replace(" ", "_")
    return f"{safe_prefix}_{datetime.now().strftime('%Y%m%d%H%M%S')}"


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    if argv is None:
        argv = sys.argv[1:]
    args = parser.parse_args(argv)

    auth, base_path = init()
    data_spider = Data_Spider()

    if args.user_url:
        output_name = args.output_name or _default_output_name("user")
        data_spider.spider_user_all_work(auth, args.user_url, base_path, args.save, output_name)
        return 0

    if args.work_urls:
        output_name = args.output_name or _default_output_name("works")
        works = [u.strip() for u in args.work_urls.split(",") if u.strip()]
        if not works:
            raise ValueError("--work-urls is empty")
        data_spider.spider_some_work(auth, works, base_path, args.save, output_name)
        return 0

    output_name = args.output_name or _default_output_name(args.query)
    if args.workers:
        logger.debug(f"workers={args.workers} (currently not used by crawler)")
    data_spider.spider_some_search_work(
        auth,
        args.query,
        args.count,
        base_path,
        args.save,
        args.sort_type,
        args.publish_time,
        args.filter_duration,
        args.search_range,
        args.content_type,
        output_name,
    )
    return 0

    # unreachable


if __name__ == "__main__":
    raise SystemExit(main())
