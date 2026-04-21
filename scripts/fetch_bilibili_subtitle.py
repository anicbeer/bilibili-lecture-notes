#!/usr/bin/env python3
"""
B站字幕获取脚本（支持多P）
用法: python fetch_bilibili_subtitle.py <BV号> [--cookie SESSDATA值] [--page N]
输出: JSON，包含视频元信息和各分P字幕（stdout）
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.parse

import requests

MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52
]


def get_mixin_key(img_key: str, sub_key: str) -> str:
    raw = img_key + sub_key
    mixed = ''.join(raw[i] for i in MIXIN_KEY_ENC_TAB)
    return mixed[:32]


def sign_wbi(params: dict, img_key: str, sub_key: str) -> dict:
    params = dict(params)
    params['wts'] = round(time.time())
    params = dict(sorted(params.items()))
    params = {
        k: ''.join(c for c in str(v) if c not in "!'()*")
        for k, v in params.items()
    }
    query = urllib.parse.urlencode(params)
    mixin_key = get_mixin_key(img_key, sub_key)
    params['w_rid'] = hashlib.md5((query + mixin_key).encode()).hexdigest()
    return params


def get_wbi_keys(session: requests.Session) -> tuple:
    resp = session.get('https://api.bilibili.com/x/web-interface/nav')
    data = resp.json()['data']['wbi_img']
    img_key = data['img_url'].rsplit('/', 1)[1].split('.')[0]
    sub_key = data['sub_url'].rsplit('/', 1)[1].split('.')[0]
    return img_key, sub_key


def get_video_info(session: requests.Session, bvid: str) -> dict:
    url = 'https://api.bilibili.com/x/web-interface/view'
    resp = session.get(url, params={'bvid': bvid})
    result = resp.json()
    if result.get('code') != 0:
        raise Exception(f"获取视频信息失败: {result.get('message', '未知错误')}")
    data = result['data']
    return {
        'aid': data['aid'],
        'cid': data['cid'],
        'title': data['title'],
        'pages': data.get('pages', [])
    }


def get_subtitles(session: requests.Session, bvid: str, cid: int, img_key: str, sub_key: str) -> list:
    params = sign_wbi({'bvid': bvid, 'cid': cid}, img_key, sub_key)
    url = 'https://api.bilibili.com/x/player/wbi/v2'
    resp = session.get(url, params=params)
    data = resp.json()
    if data.get('code') != 0:
        raise Exception(f"获取字幕列表失败: {data.get('message', '未知错误')}")
    return data['data'].get('subtitle', {}).get('subtitles', [])


def download_subtitle(session: requests.Session, subtitle_url: str) -> dict:
    if subtitle_url.startswith('//'):
        subtitle_url = 'https:' + subtitle_url
    resp = session.get(subtitle_url)
    return resp.json()


def subtitle_json_to_text(sub_json: dict) -> str:
    """将B站BCC格式字幕转为纯文本，保留时间戳信息作为段落分隔参考。"""
    body = sub_json.get('body', [])
    if not body:
        return ""

    lines = []
    current_paragraph = []
    last_end = 0.0

    for item in body:
        content = item.get('content', '').strip()
        if not content:
            continue
        start = item.get('from', 0.0)

        # 如果间隔超过2秒，开始新段落
        if current_paragraph and (start - last_end > 2.0):
            lines.append(''.join(current_paragraph))
            current_paragraph = []

        current_paragraph.append(content)
        last_end = item.get('to', start)

    if current_paragraph:
        lines.append(''.join(current_paragraph))

    return '\n\n'.join(lines)


def fetch_page_subtitle(session, bvid, page, img_key, sub_key):
    """获取单个分P的字幕，返回 (page_info_dict, text) 或 None。"""
    cid = page['cid']
    page_title = page.get('part', '')
    page_num = page.get('page', 1)

    print(f"[INFO] 正在获取第 {page_num}P: {page_title or '(无标题)'} (CID: {cid})", file=sys.stderr)

    try:
        subtitles = get_subtitles(session, bvid, cid, img_key, sub_key)
    except Exception as e:
        print(f"[WARN] 第 {page_num}P 获取字幕列表失败: {e}", file=sys.stderr)
        return None

    if not subtitles:
        print(f"[WARN] 第 {page_num}P 没有可用的字幕", file=sys.stderr)
        return None

    # 优先选择中文字幕
    selected = None
    for sub in subtitles:
        if sub.get('lan', '').startswith('zh') or '中文' in sub.get('lan_doc', ''):
            selected = sub
            break
    if not selected:
        selected = subtitles[0]

    try:
        sub_json = download_subtitle(session, selected['subtitle_url'])
        text = subtitle_json_to_text(sub_json)
    except Exception as e:
        print(f"[WARN] 第 {page_num}P 下载字幕失败: {e}", file=sys.stderr)
        return None

    if not text.strip():
        print(f"[WARN] 第 {page_num}P 字幕内容为空", file=sys.stderr)
        return None

    return {
        'page': page_num,
        'cid': cid,
        'page_title': page_title,
        'subtitle_lang': selected.get('lan_doc', selected.get('lan', '')),
        'text': text
    }


def main():
    parser = argparse.ArgumentParser(description='获取B站视频字幕（支持多P）')
    parser.add_argument('bvid', help='B站BV号，如 BV1xxxxxx')
    parser.add_argument('--cookie', default=None, help='SESSDATA cookie值（可选）')
    parser.add_argument('--page', type=int, default=None, help='指定下载第几个分P（1开始计数，不指定则下载所有分P）')
    args = parser.parse_args()

    bvid = args.bvid
    sessdata = args.cookie
    target_page = args.page

    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.bilibili.com/'
    })

    if sessdata:
        session.cookies.set('SESSDATA', sessdata, domain='.bilibili.com')

    try:
        info = get_video_info(session, bvid)
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)

    pages = info.get('pages', [])
    if not pages:
        # 单P视频 fallback
        pages = [{'cid': info['cid'], 'part': info['title'], 'page': 1}]

    print(f"[INFO] 视频标题: {info['title']}", file=sys.stderr)
    print(f"[INFO] 共 {len(pages)} 个分P", file=sys.stderr)

    if target_page is not None:
        if target_page < 1 or target_page > len(pages):
            print(f"[ERROR] 指定的分P {target_page} 不存在，共 {len(pages)} 个分P", file=sys.stderr)
            sys.exit(1)
        pages = [pages[target_page - 1]]

    try:
        img_key, sub_key = get_wbi_keys(session)
    except Exception as e:
        print(f"[ERROR] 获取WBI密钥失败: {e}", file=sys.stderr)
        sys.exit(1)

    page_results = []
    for page in pages:
        result = fetch_page_subtitle(session, bvid, page, img_key, sub_key)
        if result:
            page_results.append(result)

    if not page_results:
        print("[ERROR] 所有分P均未获取到字幕", file=sys.stderr)
        sys.exit(1)

    # 输出格式: JSON 包含元信息和各分P字幕
    output = {
        'bvid': bvid,
        'title': info['title'],
        'total_pages': len(info.get('pages', [])),
        'fetched_pages': len(page_results),
        'pages': page_results
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
