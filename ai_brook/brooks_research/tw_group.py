"""台股族群對照：半導體、其他電子、傳產、金融、生技。

現在掛牌的公司用資料庫的產業分類，已下市而查不到的用股票代號開頭判斷。分類是現在的，公司後來改行的無法還原。
"""
from pathlib import Path
import csv,numpy as np
cache=Path(__file__).resolve().parent/'cache'
if not (cache/'long_members.csv').exists():
    import importlib.util;cache=Path(importlib.util.find_spec('book_lib').origin).parent/'cache'
ELEC={'電子零組件業','電腦及週邊設備業','光電業','通信網路業','其他電子業','資訊服務業','數位雲端','電子通路業'}
PRE={'11':'水泥工業','12':'食品工業','13':'塑膠工業','14':'紡織纖維','15':'電機機械','16':'電器電纜','17':'化學工業','18':'玻璃陶瓷','19':'造紙工業','20':'鋼鐵工業','21':'橡膠工業','22':'汽車工業','25':'建材營造業','26':'航運業','27':'觀光餐旅','28':'金融保險業','29':'貿易百貨業','41':'生技醫療業','42':'食品工業','43':'塑膠工業','44':'紡織纖維','45':'電機機械','47':'化學工業','50':'鋼鐵工業','55':'建材營造業','56':'航運業','57':'觀光餐旅','58':'金融保險業','59':'貿易百貨業','60':'金融保險業','65':'生技醫療業','89':'其他業','99':'其他業'}
FAB={'2303','2311','2325','2330','2336','2337','2342','2344','2351','2363','2388','2408','2436','2441','2454','3474','5326','5346','5347','5387','6103','6286','8299','2316x'}   # 已下市的半導體公司，代號判斷不出來的
GROUP=['半導體','其他電子','傳產','金融','生技']
def industries(codes):
    d={r['stock_id']:r['industry'] for r in csv.DictReader(open(cache/'long_members.csv',encoding='utf-8-sig'))};o=[]
    for c in codes:
        c=str(c);o.append(d.get(c) or ('半導體業' if c in FAB else PRE.get(c[:2],'電子' if c[0] in '23456' or c[:2] in ('80','81','82') else '其他業')))
    return np.array(o)
def groups(codes):
    """每檔股票的大族群。"""
    return np.array(['半導體' if x=='半導體業' else '其他電子' if x in ELEC or x=='電子' else '金融' if x=='金融保險業' else '生技' if x=='生技醫療業' else '傳產' for x in industries(codes)])
