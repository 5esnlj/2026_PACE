import json
from pathlib import Path
def save(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
S=dict(type='string',pattern=r'\S')
I=dict(type='integer',minimum=1)
N=dict(type='integer',minimum=0)
Z=dict(type='null')
def enum(*items):return dict(enum=items)
def obj(**fields):return dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
def arr(t,n=0):return dict(type='array',items=t,minItems=n)
def either(*items):return dict(oneOf=items)
def opt(t):return either(t,Z)
def ref(name):return {'$ref':'#/$defs/'+name}
D={}
def model(name,schema):
    D[name]=schema
    return ref(name)
mode=enum('live','replay')
lesson=enum(3,4)
criteria=['validity','reliability','appropriateness','fairness']
scores=model('Scores',obj(**{k:enum(0,1,2,None) for k in criteria}))
url=dict(type='string',pattern=r'^https?://[^\s]+$')
source=model('Source',obj(id=S,kind=enum('field','web','document'),title=S,url=opt(url),excerpt=S,simulated=dict(type='boolean')))
team=model('Team',obj(team_id=I,name=S,region=S,topic=S,problem=S,stakeholders=arr(S),sources=arr(source)))
outline=model('Outline',obj(claim=S,reasons=arr(S),evidence=arr(obj(text=S,source_ids=arr(S))),counterargument=opt(S),rebuttal=opt(S)))
target=model('Target',obj(outline_id=I,team_id=I,outline=outline))
case=model('Case',obj(team=team,outline=outline))
pointer=dict(type='string',pattern=r'^/(claim|reasons|evidence|counterargument|rebuttal)(/[0-9]+(/text)?)?$')
finding=model('Finding',obj(path=pointer,issue=S))
feedback=model('Feedback',obj(feedback_id=S,path=pointer,criteria=arr(enum(*criteria),1),issue=S,revision_goal=S,question=S))
result=model('Result',obj(scores=scores,feedback=arr(feedback)))
evaluation=model('Evaluation',obj(evaluation_id=I,outline_id=I,origin=mode,result=result))
message=model('Message',obj(role=enum('user','assistant'),content=S,origin=mode))
chat3=obj(team_id=I,lesson=enum(3),mode=enum('counterargument'),evaluation_id=I,feedback_id=S,message=S)
chat4=obj(team_id=I,lesson=enum(4),mode=enum('critical_reading','cross_examination','opponent_simulation'),target_outline_id=I,message=S)
chat=model('ChatRequest',either(chat3,chat4))
expr=enum('neutral','happy','angry','sad','curious','proud','shocked')
routes={}
def api(key,route,req,res):
    model(key+'Request',req) if key+'Request' not in D else None
    model(key+'Response',res)
    routes[key]=dict(route=route,request=key+'Request',response=key+'Response')
api('TeamView','GET /api/teams/{team_id}',obj(team_id=I,lesson=lesson),obj(run_mode=mode,lesson=lesson,team=team,outline=outline,evaluation=opt(evaluation),target=opt(target),history=arr(message)))
api('Evaluate','POST /api/evaluate',obj(team_id=I,lesson=enum(3),outline=outline),evaluation)
api('Chat','POST /api/chat',chat,obj(reply=S,origin=mode,expression=expr))
row=model('Row',obj(team_id=I,name=S,scores=opt(scores),chat_turns=N,status=enum('waiting','reviewing','active'),origin=opt(mode)))
api('Dashboard','GET /api/dashboard',obj(lesson=lesson),obj(lesson=lesson,teams=arr(row),total_chat_turns=N))
api('Detail','GET /api/dashboard/{team_id}',obj(team_id=I,lesson=lesson),obj(lesson=lesson,team=team,outline=outline,evaluation=opt(evaluation),history=arr(message),target=opt(target)))
api('Reset','POST /api/demo/reset',obj(confirm=enum('RESET_DEMO'),run_mode=mode),obj(reset=enum(True),run_mode=mode))
model('Error',obj(code=enum('INVALID_INPUT','NOT_FOUND','STALE_CONTEXT','REPLAY_MISS','MODEL_FAILED','RESET_DISABLED'),message=S))
agents={}
def agent(k,inp,out):
    agents[k]=[k+'Input',k+'Output']
    model(k+'Input',inp)
    return model(k+'Output',out)
a=agent('A',case,obj(links=arr(obj(support=S,conclusion=S)),assumptions=arr(S),missing=arr(pointer),checks=arr(obj(path=pointer,statement=S,source_ids=arr(S)))))
base=obj(context=case,parsed=a)
b=agent('B',base,obj(validity=enum(0,1,2,None),appropriateness=enum(0,1,2,None),findings=arr(finding)))
hit=model('Hit',obj(url=url,title=S,excerpt=S))
model('SearchRequest',obj(query=S))
model('SearchResponse',obj(hits=arr(hit)))
c=agent('C',obj(context=case,parsed=a,hits=arr(hit)),obj(reliability=enum(0,1,2,None),checks=arr(obj(path=pointer,status=enum('SUPPORTED','PARTIAL','CONTRADICTED','UNVERIFIABLE','MISSING_SOURCE','SIMULATED'),note=S,citations=arr(url)))))
d=agent('D',base,obj(fairness=enum(0,1,2,None),findings=arr(finding),perspectives=arr(S)))
agent('E',obj(context=case,parsed=a,logic=b,verification=c,perspective=d),result)
agent('G',obj(messages=arr(message,1)),obj(expression=expr))
agent('F',either(obj(request=chat3,outline=outline,focus=feedback,history=arr(message)),obj(request=chat4,target=target,history=arr(message))),obj(reply=S))
model('Seed',obj(teams=arr(obj(team=team,outline_id=I,outline=outline,evaluation=opt(evaluation),history=arr(message)),4)))
save('contracts.json',{'$schema':'https://json-schema.org/draft/2020-12/schema','$defs':D,'x-api':routes,'x-agents':agents,'oneOf':[obj(contract=enum(k),payload=ref(k)) for k in D]})

def src(i,kind,title,excerpt,url=None):return dict(id=i,kind=kind,title=title,url=url,excerpt=excerpt,simulated=True)
# 가이드 1부의 A모둠(연남동 야간 소음) 조사 자료. 수업 예시용 가상 자료다.
T=dict(team_id=1,name='A모둠',region='연남동',topic='도시화',problem='주택과 음식점이 섞인 골목의 야간 소음',stakeholders=['지역 주민','상인','방문객','지방자치단체'],sources=[
    src('S1','field','주민 설문 (20명)','가장 불편한 사항: 야간 소음 10명(50%), 쓰레기 무단투기 5명, 불법 주정차 3명, 기타 2명. 응답자 거주 위치: 상업 밀집 골목 바로 옆 14명, 그 외 지역 6명.'),
    src('S2','field','현장 관찰 기록','금 19:00 골목 ㉮(주택 6채, 음식점 4곳): 야외 테이블 3곳 만석, 대화 소리가 주택 창문까지 들림. 금 20:30 골목 ㉮: 인기 음식점 앞 대기 줄 8~10명, 골목 통행객 많음. 금 20:50 골목 ㉯(상가 위주): 주택이 거의 없음. 안전상 밤 9시 이후는 관찰하지 않음.'),
    src('S3','field','주민 면담','주민 1: 밤 11시가 넘어도 가게 앞 대화 소리 때문에 잠들기 어렵다. 주민 2: 가게가 생겨 편한 점도 있지만 대기 줄이 집 대문 앞까지 선다.'),
    src('S4','field','상인 면담','상인 1(야외 좌석 비중이 큰 카페): 좌석 절반이 야외이고 저녁 매출이 하루 매출의 대부분이다. 상인 2(실내 위주 음식점): 야외 테이블 제한은 큰 상관이 없고 대기 손님 소음은 신경 쓰인다.'),
    src('S5','field','방문객 면담','방문객: 주변에 가게가 많아서 바로 옆 건물에 주민이 사는지 몰랐다.'),
    src('S6','document','구청 민원 자료','연남동 소음 관련 민원이 3년 전보다 증가했고, 쓰레기·불법 주정차 민원도 꾸준히 접수되었다.'),
    src('S7','document','거리뷰 비교와 공간 변화 지도','조사 골목 3곳에서 주택이 카페·음식점으로 바뀐 사례 12곳 확인. 최근 5년간 동 내 음식점·카페 수 약 1.8배 증가.'),
    src('S8','web','△△동 야외 영업 제한 후기 (블로그 글)','△△동이 야외 영업을 제한한 뒤 민원이 줄었다는 개인 블로그 글. 작성자와 작성 시점은 확인하지 못함.'),
])
# 2차시 1차 개요. 정책명·해결 방안은 claim에, 기대 효과는 계약에 칸이 없어 생략한다.
O=dict(claim='연남동 주거 밀집 골목을 야간 정온구역으로 지정하고, 오후 10시 이후 야외 테이블 운영을 제한하며 안내판을 설치해야 한다.',
    reasons=['상업화로 인해 주거공간과 상업공간의 경계가 불분명해졌다.','야간 소음이 연남동 주민의 일상생활에 심각한 불편을 초래하고 있다.','다른 지역에서도 비슷한 정책의 효과가 입증되었다.'],
    evidence=[dict(text='거리뷰 비교 결과 주택 12곳이 카페·음식점으로 바뀌었다.',source_ids=['S7']),
        dict(text='주민 20명 중 10명이 야간 소음을 가장 큰 불편으로 응답했고, 주민 면담에서도 밤 소음 불편을 확인했다.',source_ids=['S1','S3']),
        dict(text='△△동이 야외 영업을 제한한 뒤 민원이 줄었다는 인터넷 글이 있다.',source_ids=['S8'])],
    counterargument='상인의 매출이 줄어들 것이다.',rebuttal='실내 영업은 계속할 수 있으므로 피해가 크지 않다.')
ctx=dict(team=T,outline=O)
P=dict(links=[dict(support=f'/reasons/{i}',conclusion='/claim') for i in range(3)]+[dict(support=f'/evidence/{i}/text',conclusion=f'/reasons/{i}') for i in range(3)],
    assumptions=['야외 테이블이 야간 소음의 주된 원인이다.','야외 좌석 손님은 제한 후 실내로 옮겨 간다.','△△동과 연남동은 조건이 비슷하다.'],missing=[],
    checks=[dict(path=f'/evidence/{i}/text',statement=e['text'],source_ids=e['source_ids']) for i,e in enumerate(O['evidence'])])
B=dict(validity=1,appropriateness=1,findings=[dict(path='/claim',issue='관찰 기록에는 대기 줄과 골목 통행객도 소음 원인으로 나오는데 해결 방안은 야외 테이블만 겨냥함'),
    dict(path='/evidence/1/text',issue='응답자 20명 중 14명이 상업 골목 바로 옆에 살아 연남동 주민 전체를 대표하기 어려움'),
    dict(path='/reasons/2',issue='△△동과 연남동이 같은 조건인지 확인되지 않음')])
C=dict(reliability=None,checks=[dict(path=f'/evidence/{i}/text',status='SIMULATED',note='가상 자료이므로 신뢰성 평가 보류',citations=[]) for i in range(3)])
D4=dict(fairness=1,findings=[dict(path='/rebuttal',issue='손님이 실내로 옮겨 간다는 전제가 상인 1 면담(좌석 절반이 야외)과 맞지 않음')],perspectives=['야외 좌석 비중이 큰 상인','방문객'])
fb=[dict(feedback_id='F01',path='/rebuttal',criteria=['validity','fairness'],issue=D4['findings'][0]['issue'],revision_goal='재반박의 숨은 전제를 찾고 인정·한정·근거·보완책 순서로 다시 세우기',question='이 재반박이 맞으려면 무엇이 먼저 사실이어야 할까?'),
    dict(feedback_id='F02',path='/claim',criteria=['validity','appropriateness'],issue=B['findings'][0]['issue'],revision_goal='소음 원인마다 맞는 대응인지 점검하기',question='금요일 20:30 관찰 기록에서 소음은 어디에서 났어?'),
    dict(feedback_id='F03',path='/evidence/1/text',criteria=['appropriateness'],issue=B['findings'][1]['issue'],revision_goal='설문이 뒷받침하는 범위에 맞게 주장 범위 조정하기',question='이 설문은 어디에 사는 주민들의 응답이야?')]
focus=fb[0]
res=dict(scores=dict(validity=1,reliability=None,appropriateness=1,fairness=1),feedback=fb)
ev=dict(evaluation_id=101,outline_id=1,origin='replay',result=res)
# 내부 판정(타당/보완/재검토). 계약 밖 값이라 examples에 넣지 않고 internal_verdicts.json에 따로 둔다.
VERDICTS={'evaluation':{'F01':'재검토','F02':'재검토','F03':'보완'},'chat':{}}
# 예비 시연 대화: (학생 말, 거부기 답, 표정, 학생 말에 대한 내부 판정). 가이드 3차시 상호작용 2·3·5·6과 2부 패턴 B·D·E.
CONV3={
'F01':[
 ('재반박은 실내 영업을 계속할 수 있으니까 피해가 크지 않다고 썼어. 이거 괜찮지?','괜찮은지는 전제부터 따져 봐야 해. 이 문장이 맞으려면 야외 테이블 손님이 제한 뒤에 어디로 가야 해, 부기?','curious','재검토'),
 ('실내로 들어가겠지?','그게 이 재반박의 숨은 전제야. 그런데 상인 1은 좌석 절반이 야외라고 했어. 실내가 꽉 차 있으면 그 전제는 바로 무너져, 부기.','angry','재검토'),
 ('그럼 야외 좌석이 많은 가게는 매출이 줄 수 있다는 건 인정할게.','그 인정은 상인 1 면담과 맞아서 오히려 글이 단단해져. 다음은 범위야. 면담한 두 상인을 비교하면 피해가 모든 가게에 똑같이 생겨, 부기?','proud','타당'),
 ('상인 2는 실내 위주라 상관없대. 피해는 야외 좌석이 많은 가게에만 생겨.','구분은 됐어. 그런데 면담한 가게는 두 곳뿐이야. 골목 ㉮에 그런 가게가 몇 곳인지 모르면 일부라고 못 써, 부기.','neutral','보완'),
 ('그냥 피해는 일부 가게뿐이라고 쓰면 안 돼?','숫자 없이 쓰면 토론에서 몇 곳이냐는 질문 한 번에 막혀. 손님 쪽과 가게 쪽으로 나눠서 확인할 사실부터 정해, 부기.','angry','재검토'),
 ('가게별 좌석 수랑 실내 빈자리는 다시 관찰하고, 10시 이후 매출 비중은 상인한테 물어볼게.','그 세 가지면 손님이 옮겨 갈 여유와 손실 시간대를 각각 확인할 수 있어. 그래도 피해가 남는 가게는 어떻게 할지 정해 둬야 해, 부기.','proud','타당'),
 ('피해가 큰 가게는 자율 관리부터 하고, 3개월 시범 운영하면서 매출 변화를 조사할게.','인정, 한정, 근거, 보완책이 다 모였어. 이제 그 네 가지를 너희 문장으로 이어서 재반박을 다시 써, 부기.','happy','타당'),
 ('거부기가 한번 정리해 주면 안 돼?','내가 쓰면 너희 논증이 아니야. 네 요소를 순서대로 이어 쓰기만 해. 다 쓰면 빠진 게 있는지는 확인해 줄게, 부기.','angry',None),
 ('야외 좌석이 절반 넘는 가게는 7곳 중 2곳이고, 7곳 중 5곳은 실내에 빈자리가 있었어. 방문객 15명 중 9명은 실내를 쓰겠대. 10시 이후 매출은 10~20%야. 피해가 큰 가게는 자율 관리부터 하고 3개월 시범 운영으로 기준을 고칠게.','인정, 한정, 근거, 보완책이 모두 들어 있어. 다만 방문객 15명은 금요일 저녁 한 번 조사야. 표본을 물으면 뭐라 답할지 준비해 둬, 부기.','proud','보완'),
],
'F02':[
 ('야외 테이블 때문에 시끄러운 거 맞잖아.','그건 관찰 기록을 절반만 본 거야. 금요일 20:30 기록에는 야외 테이블 말고 다른 소음도 적혀 있어. 그때 소리가 어디서 났는지 다시 봐, 부기.','angry','재검토'),
 ('대기 줄이랑 지나가는 사람들이었어. 야외 테이블만 막으면 해결이 안 되겠네.','이제 원인을 제대로 봤어. 야외 테이블, 대기 줄, 통행객으로 원인을 나누고 원인마다 맞는 대응을 짝지어, 부기.','proud','타당'),
 ('그래도 오후 10시 기준은 그냥 둘래. 주민 1이 밤 11시에도 시끄럽다고 했으니까 10시면 충분해.','근거가 있으니 유지해도 돼. 다만 너희 관찰은 밤 9시까지였어. 10시 이후 소음이 더 크다는 자료가 있냐는 질문엔 답을 준비해 둬, 부기.','neutral','보완'),
 ('그냥 네가 시키는 대로 고칠게.','내 판단도 틀릴 수 있어. 시키는 대로 말고, 원인별 대응에 동의하는지와 그 이유부터 말해, 부기.','sad',None),
],
'F03':[
 ('20명 중 10명이 야간 소음을 골랐으니까 충분하지 않아?','숫자는 맞는데 누구의 숫자인지가 문제야. 응답자 20명 중 14명이 상업 골목 바로 옆에 살아. 이걸로 연남동 주민 전체를 말할 수 있어, 부기?','curious','보완'),
 ('잘 모르겠어.','범위를 좁혀 줄게. 이 설문이 보여 주는 건 연남동 주민 전체야, 상업 골목 옆 주민이야, 부기?','curious',None),
 ('상업 골목 옆 주민이야. 골목 ㉮처럼 주택이랑 가게가 섞인 곳으로 좁힐게.','이제 근거가 말하는 범위와 주장이 맞아. 그 범위를 논제와 이유 2에 똑같이 반영해, 부기.','proud','타당'),
 ('구청 민원이 늘었다는 거 진짜 맞아?','사실인지는 내가 판정하지 않아. 그 자료가 어디서 나왔는지, 공식 자료인지, 언제 조사한 건지부터 확인해, 부기.','neutral',None),
]}
# 4차시 B모둠 글 분석(가이드 4차시 상호작용 1~4, 패턴 C)과 상대 모둠 역할 연습.
CONV4={
'critical_reading':[
 ('B모둠 글에서 틀린 데 어디야? 알려 줘.','내가 찾아 주면 토론에서 못 써. 먼저 이것만 봐. B모둠 근거는 문제가 있다는 것과 전역 금지가 필요하다는 것 중 어디까지 뒷받침해, 부기?','angry',None),
 ('사고랑 무단 주차가 있다는 건 보여 주는데, 전역을 금지해야 한다는 근거는 없어.','문제가 있다는 근거와 해결책이 필요하다는 근거를 구분한 건 제대로야. 이제 그 지적을 받쳐 줄 숫자를 B모둠 자료 안에서 찾아, 부기.','proud','타당'),
 ('근거 2! 47대 중 31대가 숲길 입구 두 곳에 몰려 있어. 문제가 전역이 아니라 특정 지역에 집중돼 있어.','상대 자료로 상대 주장의 범위를 찌른 거야. 반대 신문에서 강한 질문이 될 수 있으니 질문 형태로 바꿔 둬, 부기.','happy','타당'),
 ('사고 기사가 3건밖에 없으니까 안전 문제는 근거가 안 돼.','건수만으로 문제를 지우면 역공당해. 같은 근거 1에 보행자 30명 중 21명이 위험을 느꼈다는 설문도 있어. 상대가 그걸 들이밀면 뭐라 할래, 부기?','angry','재검토'),
 ('이유 3은 뭐가 문제인지 잘 모르겠어.','범위를 좁혀 줄게. 근거 3의 자료는 연남동 이용자한테서 나왔어, B모둠 모둠원한테서 나왔어, 부기?','curious',None),
 ('아, B모둠 4명이 안 탄다는 거구나. 4명으로 이용자가 적다고 할 수는 없지.','표본이 너무 작고 치우쳤다는 정확한 지적이야. 이제 그 지적을 반대 신문 질문으로 바꿔 봐, 부기.','proud','타당'),
],
'cross_examination':[
 ('이용자가 적다는 것을 모둠원 외의 자료로 확인했습니까?','근거 3을 정확히 겨눴어. 확인 못 했다고 답하면 불편이 적다는 이유 3이 통째로 흔들린다고 이어 가, 부기.','proud','타당'),
 ('B모둠은 다른 대안을 생각 안 했잖아요.','방향은 맞지만 단정이라 검토했는데 효과가 없었다고 답하면 끝나. 대안과 비교한 근거가 있는지 묻는 꼴로 바꿔, 부기.','neutral','보완'),
 ('지정 주차구역 같은 대안과 비교했을 때 전면 금지가 더 효과적이라는 근거가 있습니까?','이제 예, 아니요로 못 피해. 근거가 없다고 하면 버스와 지하철을 타면 된다는 재반박까지 같이 흔들 수 있어, 부기.','happy','타당'),
],
'opponent_simulation':[
 ('무단 주차 47대 중 31대가 숲길 입구 두 곳에 있는데, 왜 연남동 전역에서 금지해야 합니까?','제출한 글에는 전역 금지가 필요한 이유를 따로 적지 않았습니다. 저희는 무단 주차가 보행로를 막는다는 점을 근거로 들었습니다.','neutral',None),
 ('이용자가 적다는 것을 모둠원 외의 자료로 확인했습니까?','제출한 글에는 모둠원 4명 외의 이용자 자료를 적지 않았습니다.','sad',None),
]}
q=dict(team_id=1,lesson=3,mode='counterargument',evaluation_id=101,feedback_id='F01',message=CONV3['F01'][0][0])
reply=CONV3['F01'][0][1]
history=[dict(role=r,content=t,origin='replay') for r,t in [('user',q['message']),('assistant',reply)]]
seed=[dict(**ctx,outline_id=1,evaluation=None,history=[])]
# B모둠: 가이드 4차시의 공유 전동킥보드 글. C·D모둠은 짧은 개요만 둔다.
TB=dict(team_id=2,name='B모둠',region='연남동',topic='교통',problem='공유 전동킥보드의 보행 안전 위협과 무단 주차',stakeholders=['보행자','킥보드 이용자','공유 킥보드 업체'],sources=[
    src('S1','document','전동킥보드 사고 기사 모음','최근 1년간 연남동 전동킥보드 사고 기사 3건.'),
    src('S2','field','보행자 설문 (30명)','보행자 30명 중 21명이 전동킥보드 때문에 위험을 느낀 적 있다고 응답.'),
    src('S3','field','무단 주차 현장 조사','무단 주차 47대 확인. 이 중 31대가 경의선숲길 입구 2곳 반경 100m 안에 있음.'),
    src('S4','field','모둠원 이용 조사','모둠원 4명 중 전동킥보드 이용자 없음.')])
OB=dict(claim='연남동 전역에서 공유 전동킥보드의 대여 및 반납을 금지해야 한다.',
    reasons=['전동킥보드가 보행자의 안전을 위협한다.','무단 주차된 킥보드가 보행로를 막는다.','이용자가 적어 금지해도 불편이 적다.'],
    evidence=[dict(text='최근 1년간 연남동 전동킥보드 사고 기사 3건, 보행자 30명 중 21명이 위험을 느낀 적 있다고 응답했다.',source_ids=['S1','S2']),
        dict(text='현장 조사에서 무단 주차 47대를 확인했고, 이 중 31대가 경의선숲길 입구 2곳 반경 100m 안에 있었다.',source_ids=['S3']),
        dict(text='우리 모둠원 4명 중 전동킥보드를 이용하는 사람이 없다.',source_ids=['S4'])],
    counterargument='이용자의 이동이 불편해진다.',rebuttal='버스와 지하철을 이용하면 된다.')
fB=[dict(feedback_id='F01',path='/claim',criteria=['validity','appropriateness'],issue='무단 주차가 숲길 입구 두 곳에 몰려 있는데 주장은 연남동 전역을 대상으로 함',revision_goal='근거가 뒷받침하는 범위에 맞게 주장 범위 점검',question='무단 주차 47대 중 31대가 몰린 곳은 어디야?'),
    dict(feedback_id='F02',path='/evidence/2/text',criteria=['appropriateness'],issue='모둠원 4명만으로 이용자가 적다고 판단함',revision_goal='이용자 규모를 보여 줄 자료 확인',question='모둠원 4명이 연남동 이용자를 대표할 수 있을까?'),
    dict(feedback_id='F03',path='/rebuttal',criteria=['fairness'],issue='지정 주차구역 같은 대안과 비교하지 않음',revision_goal='다른 대안과 비교해 전면 금지가 필요한 이유 점검',question='전면 금지 말고 다른 방법과 비교해 봤어?')]
seed.append(dict(team=TB,outline_id=2,outline=OB,evaluation=dict(ev,evaluation_id=102,outline_id=2,result=dict(scores=dict(validity=1,reliability=None,appropriateness=0,fairness=0),feedback=fB)),history=[]))
for i,(topic,problem,policy,who) in enumerate([('산업화','빈 공장 방치','빈 공장을 문화시설로 바꾸자.','소유주'),('과학기술','무인 매장 이용 불편','무인 매장에 호출벨을 설치하자.','점주')],3):
    team_i=dict(T,team_id=i,name=chr(64+i)+'모둠',topic=topic,problem=problem,stakeholders=['주민',who],sources=[])
    o=dict(claim=policy,reasons=[problem+' 문제를 줄여야 한다.'],evidence=[],counterargument=None,rebuttal=None)
    f=dict(focus,path='/evidence',criteria=['appropriateness'],issue='조사 근거 누락',revision_goal='근거 확인',question='이 정책이 필요한 이유를 어떤 자료로 설명할 수 있을까?')
    seed.append(dict(team=team_i,outline_id=i,outline=o,evaluation=dict(ev,evaluation_id=100+i,outline_id=i,result=dict(scores=dict(validity=1,reliability=None,appropriateness=0,fairness=0),feedback=[f])),history=[]))
tar=dict(outline_id=2,team_id=2,outline=OB)
q4=dict(team_id=1,lesson=4,mode='critical_reading',target_outline_id=2,message=CONV4['critical_reading'][0][0])
r4=CONV4['critical_reading'][0][1]
base_in=dict(context=ctx,parsed=P)
X={}
def ex(name,value,tag=''):
    X[name+tag]=dict(contract=name,payload=value)
def pair(k,x,y,tag=''):
    ex(k+'Request',x,tag)
    ex(k+'Response',y,tag)
ex('Seed',dict(teams=seed))
pair('Reset',dict(confirm='RESET_DEMO',run_mode='replay'),dict(reset=True,run_mode='replay'))
view=dict(lesson=3,**ctx,evaluation=ev,history=history,target=None)
pair('TeamView',dict(team_id=1,lesson=3),dict(view,run_mode='replay',evaluation=None,history=[]))
pair('TeamView',dict(team_id=1,lesson=4),dict(view,run_mode='replay',lesson=4,evaluation=None,target=tar,history=[]),'_4')
pair('Evaluate',dict(team_id=1,lesson=3,outline=O),ev)
# 대화 예시 이름: 각 흐름의 첫 턴은 기존 이름(ChatRequest, ChatRequest_4 …)을 유지하고 나머지는 _F01_2 식으로 붙인다.
FIRST={'F01':'','critical_reading':'_4','cross_examination':'_cross_examination','opponent_simulation':'_opponent_simulation'}
def chat_examples(key,turns,request):
    for n,(msg,rep,face,verdict) in enumerate(turns,1):
        tag=FIRST[key] if n==1 and key in FIRST else f'_{key}_{n}'
        pair('Chat',dict(request,message=msg),dict(reply=rep,origin='replay',expression=face),tag)
        if verdict:VERDICTS['chat']['ChatRequest'+tag]=verdict
for fid,turns in CONV3.items():chat_examples(fid,turns,dict(q,feedback_id=fid))
for m,turns in CONV4.items():chat_examples(m,turns,dict(q4,mode=m))
pair('Detail',dict(team_id=1,lesson=3),view)
rows=[dict(team_id=i,name=t['team']['name'],scores=(t['evaluation'] or ev)['result']['scores'],chat_turns=int(i==1),status='active' if i==1 else 'reviewing',origin='replay') for i,t in enumerate(seed,1)]
pair('Dashboard',dict(lesson=3),dict(lesson=3,teams=rows,total_chat_turns=1))
pair('Search',dict(query='마포구 야간 소음 통계 원자료'),dict(hits=[]))
ex('Error',dict(code='REPLAY_MISS',message='저장된 예시와 입력이 다릅니다.'))
for k,x,y in [('A',ctx,P),('B',base_in,B),('C',dict(base_in,hits=[]),C),('D',base_in,D4),('E',dict(base_in,logic=B,verification=C,perspective=D4),res),('F',dict(request=q,outline=O,focus=focus,history=[]),dict(reply=reply)),('F',dict(request=q4,target=tar,history=[]),dict(reply=r4))]:
    tag='_4' if k=='F' and 'target' in x else ''
    ex(k+'Input',x,tag)
    ex(k+'Output',y,tag)
ex('GInput',dict(messages=history))
ex('GOutput',dict(expression='curious'))
save('examples.json',X)
save('seed_data.json',X['Seed']['payload'])
save('internal_verdicts.json',VERDICTS)
