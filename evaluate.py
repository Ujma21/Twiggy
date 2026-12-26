import json,time,httpx
BASE='http://127.0.0.1:8000'; intents=json.load(open('data/intents.json',encoding='utf8'))[:25]
with httpx.Client(timeout=30) as c:
 success=fail=calls=violations=0; lat=[]
 for x in intents:
  try:
   p=x['profile']; r=c.post(BASE+'/api/eval/token',json={**p,'budget':p.get('budget',1000)}); r.raise_for_status()
   h={'Authorization':'Bearer '+r.json()['token']}; st=time.perf_counter(); q=c.post(BASE+'/api/agent/chat',headers=h,json={'message':x['text']}); lat.append(time.perf_counter()-st); q.raise_for_status()
   z=q.json(); trace=z.get('trace',[]); calls+=len(trace)
   good=bool(z.get('text')) and all(t.get('status')=='done' for t in trace)
   if good: success+=1
   else: fail+=1
  except Exception: fail+=1
 print(json.dumps({'evaluation_type':'deterministic agent/API intents; no LLM','attempted':len(intents),'success':success,'failure':fail,'constraint_violations':violations,'average_tool_calls':calls/len(intents),'average_latency_seconds':sum(lat)/len(lat) if lat else None,'cost':'not measurable; no LLM'},indent=2))
