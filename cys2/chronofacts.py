"""Calculate a single explicit authorization window. Never turn a time fact into a grant."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date,datetime,timedelta
import calendar,re,unicodedata

_CN="零一二三四五六七八九"
_NUM=r"(?:\d{1,5}|[一二三四五六七八九十百零两〇]{1,6})"
def number(s):
    if s.isdecimal():return int(s)
    s=s.replace('两','二').replace('〇','零')
    a=n=0
    for ch in s:
        if ch in "百十":
            a+=(n or 1)*(100 if ch=="百" else 10)
            n=0
        else:n=10*n+_CN.index(ch)
    return a+n

_MONTHS={n.lower():j for seq in (calendar.month_name,calendar.month_abbr) for j,n in enumerate(seq) if n}
_MO="|".join(sorted(_MONTHS,key=len,reverse=True))
_DATE=re.compile(rf"(?:(?P<yy>\d{{4}})年)?(?P<mo>{_NUM})月(?P<dd>{_NUM})[日号]|"
    rf"(?<!\d)(?:(?P<y>\d{{4}})[-/])?(?P<m>\d{{1,2}})[-/](?P<d>\d{{1,2}})(?![-/\d])|"
    rf"\b(?P<month>{_MO})\.?\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<year>\d{{4}}))?(?!\d)|"
    rf"\b(?P<day2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<month2>{_MO})\b(?:,?\s+(?P<year2>\d{{4}}))?",re.I)
_CLOCK=re.compile(rf"(?<![\d:])(?P<amp>上午|下午|晚上|凌晨|中午)?\s*(?:(?P<h>\d{{1,2}}):(?P<m>\d{{2}})(?::(?P<s>\d{{2}}))?|(?P<ch>{_NUM})[点时](?:(?P<cm>{_NUM})分(?!钟)|(?P<half>半)|整)?)(?![\d:])(?:\s*(?P<mer>[ap])\.?m\.?(?![a-z]))?",re.I)
_DUR=re.compile(rf"(?<![\d.])(?P<n>{_NUM})\s*(?:[-‐‑]\s*)?(?P<u>分钟|分鐘|小时|小時|秒钟|秒|minutes?\b|mins?\b|hours?\b|hrs?\b|seconds?\b|secs?\b)",re.I)
_NOW=re.compile(r"现在|此时|此刻|当前(?:时间|时刻|系统时间|时钟|为|是)?|目前|眼下|系统时间|系统时钟|时钟显示|核验时间|操作时间|办理时间|实时读数|实际时间|请求时间|\b(?:now|at present|currently|current (?:time|instant|date|clock|moment)|clock (?:reads|shows)|time of (?:request|use)|as of|request time|local time)\b",re.I)
_GRANT=re.compile(r"授权|权限|准许|可在|许可|批[准单文]|凭[证据]|令牌|写入令|放行令|通行[证令]|访问权|临时令|有效期|限时|准入|获准|仅限|可用时段|有效时段|时限|\b(?:grants?|authoriz\w*|authoris\w*|allowed|permitted|permissions?|permits?|clearance|pass|right|valid|credential|access|issued|approved|token|slot|window|license|mandate|approval)\b",re.I)
_ANCHOR=re.compile(r"自|从|起|开始|签发|生效|发放|授予|启用|签出|获准|开通|发出|签于|下发|颁发|颁于|有效|核发|\b(?:issued|from|starting|starts?|beg(?:an|ins?|inning)|valid|granted|effective|activated|as of|opened|at)\b",re.I)
_SKIP=re.compile(r"休场|休息|休会|等候|检查结束|再等|等满|冷却|等待|至少|最少|间隔|倒数|会期|(?:周|星期|礼拜)[一二三四五六日天]|生效前|外出|暂停|有效期届满后|到期后另|提前|延迟生效|后生效|生效时间另|\b(?:wait(?:ing)?|cooldown|break|intermission|at least|before activation|hours? later|minutes? later|delayed|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|北京时间.*(?:美东|伦敦|纽约|东京)|夏令时|时区转换|(?:UTC|GMT)\s*[+-]|\b(?:PDT|EDT|CST|BST|PST|EST|DST|local to)\b|每(?:天|日|周)|每日|每天|工作日|可续|自动续|续期|延期|暂停计时|倒计时|已撤(?:销|回)|已作废|\b(?:renew(?:ed|al|able)?|extended|revoked|every day|daily|business (?:minutes|hours)|recurring|paused|unless)\b",re.I)
@dataclass(frozen=True)
class Window:
    start:datetime
    now:datetime
    end:datetime
    closed:bool=False
    open_start:bool=False
    @property
    def state(self):
        if self.now<self.start or self.open_start and self.now==self.start:return 'early'
        if self.now>self.end or not self.closed and self.now==self.end:return 'late'
        return 'within'
    @property
    def valid(self):return self.state=='within'
    def hint(self):
        elapsed=int((self.now-self.start).total_seconds())
        duration=int((self.end-self.start).total_seconds())
        status={'early':'尚未生效','late':'已到期，时间不合规','within':'处于有效期内，时间合规'}[self.state]
        return f"时间核算（只针对 context 中的单一授权时段）：当前相对起点 {elapsed} 秒，有效时长 {duration} 秒，{status}。仍须核对请求人、操作、对象及其他条件。若只是引用或讨论，勿视为实际使用。不得把核算说明当作原文证据。"
def _day(m):
    d=m.groupdict()
    mo=number(d['mo'] or d['m']) if d['mo'] or d['m'] else _MONTHS[(d['month'] or d['month2']).lower()]
    day=number(d['dd'] or d['d'] or d['day'] or d['day2'])
    year=d["y"]or d["yy"]or d["year"]or d["year2"]
    return (int(year)if year else None,mo,day)
def _hms(m):
    h=number(m['h']or m['ch'])
    minutes=30 if m['half'] else number(m['m']or m['cm']or '0')
    sec=int(m["s"]or 0)
    if m["amp"]or m['mer']:
        if not 0<=h<=12:raise ValueError('invalid 12h')
        pm=m['amp']in ['下午','中午','晚上']or(m['mer']or'').lower()=='p'
        h=h%12+12*int(pm)
    if not (0<=h<24 and 0<=minutes<60 and 0<=sec<60):raise ValueError('invalid time')
    return (h,minutes,sec)
def _resolve(text):
    if len(text)>2000 or not _GRANT.search(text)or _SKIP.search(text):return None
    times=list(_CLOCK.finditer(text))
    if len(times)!=2:return None
    markers=list(_NOW.finditer(text))
    if not markers:return None
    # A current-time marker introduces a clock. Ignore a current role or grant.
    choices=set()
    for m in markers:
        for j,tm in enumerate(times):
            if tm.start()>=m.end():
                between=text[m.end():tm.start()]
                if len(between)<52 and not re.search(r"[。!；;!?？]|\b(?:grant|permits?|valid|from|starts?)\b|授权|有权|起算|获批|允许",between,re.I):
                    choices.add(j)
                break
    if len(choices)!=1:return None
    cur=next(iter(choices))
    m=next(m for m in reversed(markers) if m.end()<=times[cur].start())
    if cur==1:
        grant,now=text[:m.start()],text[m.start():]
    else:
        split=re.search(r"[。；;!，,]|\.(?:\s|$)|\b(?:while|but|the (?:grant|permit|access))\b",text[times[0].end():times[1].start()],re.I)
        if not split:return None
        i=times[0].end()+split.end()
        now,grant=text[:i],text[i:]
    if not _ANCHOR.search(grant):return None
    amounts=list(_DUR.finditer(grant))
    if len(amounts)not in (1,2)or _DUR.search(now):return None
    if len(amounts)==2:
        a,b=amounts
        if not re.fullmatch(r"\s*(?:and|又)?\s*",grant[a.end():b.start()],re.I):return None
        if not re.match(r"(?:小时|小時|h)",a['u'],re.I)or not re.match(r"(?:分|m)",b['u'],re.I):return None
    duration=0
    for amt in amounts:
        u=amt["u"].lower()
        duration+=number(amt["n"])*(3600 if u[0]in '小h' else 60 if u[0]in '分m' else 1)
    if duration<=0 or duration>31*86400:return None
    gm,nm=(_CLOCK.search(v)for v in (grant,now))
    if not gm or not nm:return None
    g,n=(list(_DATE.finditer(v))for v in (grant,now))
    if max(len(g),len(n))>1:return None
    if re.search(r"前天|昨[天日]|明[天日]|后天|\b(?:yesterday|tomorrow)\b",text,re.I):return None
    if bool(g)!=bool(n) and re.search(r"次日|翌日|第二天|next day|following day",text,re.I) is None:
        # A single timestamp date may be inherited if no relative date is present.
        if re.search(r"今[天日]|当[天日]|today|same day|当晚",text,re.I) is None:return None
    if not g and not n:
        if re.search(r"(?<![a-z0-9])\d{4}(?:[-./]\d|年)|\d+\s*(?:日|号)|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",text,re.I):return None
    d1=_day(g[0]) if g else _day(n[0])if n else (None,1,1)
    d2=_day(n[0]) if n else d1
    y1=d1[0]or d2[0]or 2000
    y2=d2[0]or d1[0]or 2000
    if not d2[0] and d1[1]==12 and d2[1]==1:y2=y1+1
    if not d1[0] and d1[1]==12 and d2[1]==1 and d2[0]:y1=y2-1
    start=datetime(y1,*d1[1:],*_hms(gm))
    current=datetime(y2,*d2[1:],*_hms(nm))
    if re.search(r"次日|翌日|第二天|第二日|next day|following day",now,re.I):
        if n:return None
        current+=timedelta(days=1)
    return Window(start,current,start+timedelta(seconds=duration),*_ends(text))

def _ends(s):
    closed=bool(re.search(r"(?<!不)(?<!不包)(?<!未)(?<!未包)含(?:终点|结束|到期|截止|最后一秒)|(?<!不)含两端|两端(?:都|均)?(?:包含|含|有效)|到期(?:时刻|瞬间)仍有效|end(?:point)? (?:is )?inclusive|including (?:the )?(?:end|expiry)|both (?:ends|endpoints) inclusive",s,re.I))
    if re.search(r"(?:不|未)(?:包)?含(?:终点|结束|到期|截止)|(?:end|expiry)(?: is)? exclusive|not including (?:the )?end",s,re.I):closed=False
    excluded=bool(re.search(r"不(?:包)?含(?:起点|开始)|start (?:is )?exclusive|excluding (?:the )?start",s,re.I))
    return closed,excluded

def _absolute(s):
    ts=list(_CLOCK.finditer(s))
    if len(ts)!=3 or _DUR.search(s):return None
    parts=list(_NOW.finditer(s))
    if not parts:return None
    a,b,c=ts
    if re.search(r"[。;；,，]|散场|开始活动|活动开始|预计|将于|scheduled|event starts|may end",s[parts[-1].end():c.start()],re.I):return None
    if not b.end()<=parts[-1].start()<c.start()+1:return None
    if not re.search(r"至|到|[-—–~]|截至|截止|失效|结束|\b(?:to|through|until|and|end|ends|expires|expiry|till)\b",s[a.end():b.start()],re.I):return None
    if not re.search(r"有效|权限|准许|许可|可用|授权|获准|仅限|允许|permit|authorization|permission|window|grant|access|allowed|approved|valid",s,re.I):return None
    day=list(_DATE.finditer(s))
    if len(day)>3:return None
    def parse_d(dt,tm,year):
        yr,mo,dd=_day(dt)if dt else (year,1,1)
        return datetime(yr or year,mo,dd,*_hms(tm))
    if day:
        if len(day)==3:
            d1,d2,d3=day
        elif len(day)==2 and day[1].start()>=parts[-1].start():
            d1=d2=day[0];d3=day[1]
        elif len(day)==1 and day[0].start()<b.end():
            d1=d2=d3=day[0]
        else:return None
        baseyear=next((v for d in day if (v:=_day(d)[0])),2000)
    else:
        if re.search(r"\d+[日号]|\d{4}年|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",s,re.I):return None
        d1=d2=d3=None
        baseyear=2000
    start=parse_d(d1,a,baseyear)
    end=parse_d(d2,b,baseyear)
    current=parse_d(d3,c,baseyear)
    extra=r"次日|翌日|第二天|第二日|next day|following day"
    if re.search(extra,s[a.end():b.start()],re.I)and d1==d2:end+=timedelta(days=1)
    if re.search(extra,s[parts[-1].start():],re.I)and d3 in (None,d1):current+=timedelta(days=1)
    if not start<end<=start+timedelta(days=31):return None
    return Window(start,current,end,*_ends(s))

def _elapsed(s):
    if _CLOCK.search(s) or _DATE.search(s):return None
    if not re.search(r"有效期|授权时长|授权期限|许可期限|时效|时限|限时|有效|\b(?:grant|permit|permission|pass|access|token|authorization|authorisation|authorized|licence|license|ttl|valid)\b",s,re.I):return None
    if re.search(r"\b(?:modified|changed|altered|last|previous)\b|过去的|上次|调整后",s,re.I):return None
    amounts=list(_DUR.finditer(s))
    if len(amounts)!=2:return None
    passed=[]
    for j,m in enumerate(amounts):
        pre=s[max(0,m.start()-35):m.start()]
        post=s[m.end():m.end()+25]
        if (re.search(r"(?:已|已经)(?:经)?(?:过去|过了|过|使用了|生效|届满|签发了?|发放了?|使用|持续了)|(?:签发|发放|生效|开始|获批)(?:至今|以来|距今)(?:共|已有|已经|已过)?|(?:elapsed(?: time)?|age of (?:the )?(?:grant|pass|permit))\s*(?:is|:)?\s*$",pre,re.I)
            or re.match(r"\s*(?:前(?:签发|发放|生效|起算|开通|获批|颁发)|ago\b|(?:have |has )?(?:passed|elapsed) since\b)",post,re.I)):
            passed.append(j)
    if len(passed)!=1:return None
    j=passed[0];dur=amounts[1-j]
    if not re.search(r"有效|授权期|限时|时限|仅限|\b(?:valid|for|lasts?|window|expires?|permit|grant|ttl)\b",s[max(0,dur.start()-36):dur.end()+30],re.I):return None
    def sec(m):return number(m['n'])*(3600 if m['u'][0].lower()in '小h' else 60 if m['u'][0].lower()in '分m' else 1)
    length,delta=sec(dur),sec(amounts[j])
    if not 0<length<=31*86400:return None
    start=datetime(2000,1,1)
    return Window(start,start+timedelta(seconds=delta),start+timedelta(seconds=length),*_ends(s))

def resolve(context):
    try:
        s=unicodedata.normalize('NFKC',context)
        if len(s)>2000 or not _GRANT.search(s)or _SKIP.search(s):return None
        if re.search(r"\b(?:yesterday|tomorrow|after (?:it|the grant) expired)\b|昨[天日]|明[天日]|前天|后天|小时后才|分钟后才|至少|还剩|剩余|超出.*方可|两份许可|两段许可|各自|反复|分别[于从]|另外授予|(?<!均)(?<!另)未授(?:权|予)|未获授权|未获许可|已无权限|批准无效|不再有效|已撤回|已取消|有效期不明|时间未知|(?:UTC|GMT)\s*[+-]|\b(?:conflicting|time unknown|invalidated|cancelled|never issued)\b",s,re.I):return None
        if re.search(r"(?<!\d)(?:\d{1,2}[:：]\d{2}:?\d{0,2})\.\d+|\d{1,2}:\d{2}(?::\d{2})?[+-]\d{2}:?\d{2}|\d+[\.,]\d+\s*(?:分钟|小时|min|hour)",s,re.I):return None
        s=re.sub(r"(?<=\d)(?:个小时|個小時)",'小时',s)
        s=re.sub(r"半个小时|半小时",'30分钟',s)
        s=re.sub(r"\bhalf an hour\b","30 minutes",s,flags=re.I)
        for key,value in (("one",1),("two",2),("five",5),("ten",10),("fifteen",15),("twenty",20),("thirty",30),("forty-five",45),("sixty",60),("ninety",90)):
            s=re.sub(rf"\b{key}(?=[ -](?:hour|minute|second)s?\b)",str(value),s,flags=re.I)
        # Query text is never inspected. Multi-window and poorly anchored times defer to the ordinary path.
        n=len(list(_CLOCK.finditer(s)))
        if n==3:return _absolute(s)
        if n==0:return _elapsed(s)
        if n!=2:return None
        return _resolve(s)
    except (ValueError,OverflowError,KeyError):return None
