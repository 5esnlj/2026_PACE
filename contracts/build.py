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
T=dict(team_id=1,name='A모둠',region='연남동',topic='도시화',problem='야간 소음',stakeholders=['주민','상인'],sources=[dict(id='S1',kind='field',title='가상 설문',url=None,excerpt='20명 중 10명이 야간 소음 선택',simulated=True)])
O=dict(claim='오후 10시 이후 야외 좌석을 제한하자.',reasons=['야간 소음으로 주민이 불편하다.'],evidence=[dict(text='주민 20명 중 10명이 야간 소음을 선택했다.',source_ids=['S1'])],counterargument='상인 매출이 감소할 수 있다.',rebuttal='실내 영업이 가능해 영향은 작을 것이다.')
ctx=dict(team=T,outline=O)
P=dict(links=[dict(support='/reasons/0',conclusion='/claim'),dict(support='/evidence/0/text',conclusion='/reasons/0')],assumptions=['야외 좌석이 소음의 원인이다.'],missing=[],checks=[dict(path='/evidence/0/text',statement=O['evidence'][0]['text'],source_ids=['S1'])])
B=dict(validity=1,appropriateness=1,findings=[dict(path='/claim',issue='설문에서 소음 원인은 확인되지 않음')])
C=dict(reliability=None,checks=[dict(path='/evidence/0/text',status='SIMULATED',note='가상 자료이므로 신뢰성 평가 보류',citations=[])])
D4=dict(fairness=1,findings=[dict(path='/rebuttal',issue='매출 영향 추정 근거 부족')],perspectives=['상인'])
focus=dict(feedback_id='F01',path='/claim',criteria=['validity','appropriateness'],issue=B['findings'][0]['issue'],revision_goal='소음 원인과 정책의 관계 점검',question='설문에서 소음의 원인까지 알 수 있을까?')
res=dict(scores=dict(validity=1,reliability=None,appropriateness=1,fairness=1),feedback=[focus])
ev=dict(evaluation_id=101,outline_id=1,origin='replay',result=res)
q=dict(team_id=1,lesson=3,mode='counterargument',evaluation_id=101,feedback_id='F01',message='밖에서 대화하면 시끄럽잖아.')
reply='그럴 수 있지. 이 골목에서도 그랬다는 걸 어떤 기록에서 확인할 수 있어?'
history=[dict(role=r,content=t,origin='replay') for r,t in [('user',q['message']),('assistant',reply)]]
seed=[dict(**ctx,outline_id=1,evaluation=None,history=[])]
for i,(topic,problem,policy,who) in enumerate([('교통','무단 주차','공유 킥보드 대여를 전면 금지하자.','이용자'),('산업화','빈 공장 방치','빈 공장을 문화시설로 바꾸자.','소유주'),('과학기술','무인 매장 이용 불편','무인 매장에 호출벨을 설치하자.','점주')],2):
    team_i=dict(T,team_id=i,name=chr(64+i)+'모둠',topic=topic,problem=problem,stakeholders=['주민',who],sources=[])
    o=dict(claim=policy,reasons=[problem+' 문제를 줄여야 한다.'],evidence=[],counterargument=None,rebuttal=None)
    f=dict(focus,path='/evidence',issue='조사 근거 누락',revision_goal='근거 확인',question='이 정책이 필요한 이유를 어떤 자료로 설명할 수 있을까?')
    seed.append(dict(team=team_i,outline_id=i,outline=o,evaluation=dict(ev,evaluation_id=100+i,outline_id=i,result=dict(scores=dict(validity=1,reliability=None,appropriateness=0,fairness=0),feedback=[f])),history=[]))
tar=dict(outline_id=2,team_id=2,outline=seed[1]['outline'])
q4=dict(team_id=1,lesson=4,mode='critical_reading',target_outline_id=2,message='전면 금지는 과하다고 생각해.')
r4='상대 글에서 어떤 표현을 보고 그렇게 판단했어?'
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
pair('Chat',q,dict(reply=reply,origin='replay',expression='curious'))
pair('Chat',q4,dict(reply=r4,origin='replay',expression='curious'),'_4')
for m in ['cross_examination','opponent_simulation']:
    pair('Chat',dict(q4,mode=m,message='문제가 발생한 장소는 어디인가요?'),dict(reply='이 질문으로 어느 주장을 확인하려는 거야?' if m=='cross_examination' else '제출한 글에는 구체적인 장소를 적지 않았습니다.',origin='replay',expression='curious' if m=='cross_examination' else 'neutral'),'_'+m)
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
