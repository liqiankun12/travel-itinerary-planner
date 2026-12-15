import sys,tempfile,threading,time,json,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str((Path(__file__).resolve().parents[1]/'backend')))
import main,uvicorn
with tempfile.TemporaryDirectory() as folder:
 main.DB=Path(folder)/'test.db'
 server=uvicorn.Server(uvicorn.Config(main.app,host='127.0.0.1',port=18001,log_level='error'))
 thread=threading.Thread(target=server.run,daemon=True);thread.start()
 for i in range(100):
  if server.started:break
  time.sleep(.05)
 def req(path,body=None,method=None):
  request=urllib.request.Request('http://127.0.0.1:18001/api/v1'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'},method=method)
  try:
   with urllib.request.urlopen(request) as r:return r.status,json.load(r)
  except urllib.error.HTTPError as e:return e.code,json.load(e)
 status,response=req('/trips',{'name':'验证旅行','startDate':'2026-12-01','dayCount':3,'budgetLimitCents':10000})
 assert status==201
 trip=response['data'];assert len(trip['days'])==3
 trip['days'][0]['items']=[{'id':'item-1','attractionId':'spot-1','order':0,'durationMinutes':60}]
 trip['baseRevision']=trip['revision']
 assert req('/trips/'+trip['id'],trip,'PUT')[0]==200
 assert req('/trips/'+trip['id'])[1]['data']['days'][0]['items'][0]['id']=='item-1'
 assert req('/trips/'+trip['id'],trip,'PUT')[0]==409
 latest=req('/trips/'+trip['id'])[1]['data'];latest['baseRevision']=latest['revision'];latest['days'][0]['items'][0]['attractionId']='invalid'
 assert req('/trips/'+trip['id'],latest,'PUT')[0]==400
 assert req('/trips/'+trip['id'])[1]['data']['days'][0]['items'][0]['attractionId']=='spot-1'

 import copy
 baseline=req('/trips/'+trip['id'])[1]['data']
 baseline['baseRevision']=baseline['revision']
 mutations=[
  lambda b:b.update(days=None),
  lambda b:b.update(days={}),
  lambda b:b['days'][0].update(items='bad'),
  lambda b:b['days'][0].update(items=[None]),
  lambda b:b['days'][0].update(expenses=[{'id':'e1','name':'food','amountCents':-1}]),
  lambda b:b['days'][0].update(expenses=[{'id':'e1','name':'food','amountCents':1.5}]),
  lambda b:b['days'][0].update(expenses=[{'id':'e1','name':'food','amountCents':True}]),
  lambda b:b['days'][0].update(expenses=[{'id':'e1','name':'food','amountCents':100000001}]),
  lambda b:b['days'][0].update(startMinutes='09:00'),
  lambda b:b['days'][0]['items'][0].update(durationMinutes=True),
  lambda b:b['days'][1].update(id=b['days'][0]['id']),
  lambda b:b.update(baseRevision=True),
 ]
 for mutation in mutations:
  bad=copy.deepcopy(baseline);mutation(bad)
  status,error=req('/trips/'+trip['id'],bad,'PUT')
  assert status==400,(status,error)
  assert error['code']=='VALIDATION_ERROR'
  assert req('/trips/'+trip['id'])[1]['data']['revision']==baseline['revision']
 assert req('/trips/999999',baseline,'PUT')[0]==404
 valid=copy.deepcopy(baseline)
 valid['days'][0]['expenses']=[{'id':'food','name':'餐费','amountCents':2300}]
 status,saved=req('/trips/'+trip['id'],valid,'PUT')
 assert status==200 and saved['code']=='TRIP_SAVED'
 assert saved['data']['days'][0]['expenses'][0]['amountCents']==2300

 assert len(req('/places')[1]['data'])==18
 assert len(req('/places?type=food')[1]['data'])==6
 assert req('/places?type=invalid')[0]==400
 assert len(req('/places?keyword=%E5%8D%9A%E7%89%A9')[1]['data'])==1
 current=req('/trips/'+trip['id'])[1]['data'];current['baseRevision']=current['revision']
 item=current['days'][0]['items'][0]
 assert item['placeId']=='spot-1' and item['estimatedCostCents']==0 and item['costCategory']=='ticket'
 item.pop('attractionId');item['estimatedCostCents']=9999
 status,out=req('/trips/'+trip['id'],current,'PUT');assert status==200
 assert out['data']['days'][0]['items'][0]['estimatedCostCents']==0
 current=out['data'];current['baseRevision']=current['revision']
 bad=copy.deepcopy(current);bad['days'][0]['items'][0]['placeId']='spot-2'
 assert req('/trips/'+trip['id'],bad,'PUT')[0]==400
 assert req('/trips/'+trip['id'])[1]['data']['revision']==current['revision']
 # Repeated normalization persists the same IDs and expenses.
 assert req('/trips/'+trip['id'],current,'PUT')[0]==200
 assert req('/trips/'+trip['id'])[1]['data']['days'][0]['expenses'][0]['amountCents']==2300
 data=req('/recommendations?type=food&tags=%E9%9D%A2%E9%A3%9F&startMinutes=720&availableMinutes=120&maxCostCents=5000')[1]['data']
 assert data and data[0]['id']=='food-2' and data[0]['matchCount']==1
 assert data==req('/recommendations?type=food&tags=%E9%9D%A2%E9%A3%9F&startMinutes=720&availableMinutes=120&maxCostCents=5000')[1]['data']
 assert req('/recommendations?type=food&maxCostCents=0')[1]['data']==[]
 assert req('/recommendations?startMinutes=-1')[0]==400
 assert req('/recommendations?availableMinutes=0')[0]==400
 assert req('/recommendations?type=invalid')[0]==400
 assert req('/recommendations?startMinutes=1439&availableMinutes=1')[1]['data']==[]
 assert req('/recommendations?startMinutes=bad')[0]==400
 for typ in ['attraction','food','leisure']:
  for start in [420,720,1200]:
   for budget in [0,3000,100000]:
    code,body=req('/recommendations?type='+typ+'&startMinutes='+str(start)+'&availableMinutes=120&maxCostCents='+str(budget));assert code==200
    values=body['data'];assert all(p['type']==typ and p['estimatedCostCents']<=budget and max(start,p['openMinutes'])+p['defaultDurationMinutes']<=min(p['closeMinutes'],start+120) for p in values)
    assert values==sorted(values,key=lambda p:(-p['matchCount'],p['estimatedCostCents'],p['id']))
 assert req('/recommendations?tags=%E9%9D%A2%E9%A3%9F,%E9%9D%A2%E9%A3%9F&type=food&startMinutes=720')[1]['data'][0]['matchCount']==1
 server.should_exit=True;thread.join(5)
print('PASS 27 recommendation combinations, duplicate tags; S5-B01 deterministic ranking, tag match, empty, closed/short slot and invalid input; S4-B01 place filters, legacy normalization, placeId-only save, mismatch rollback, protected snapshot, repeated normalization; stability HTTP: baseline plus 12 malformed input cases, rollback, 404/409, valid expenses and TRIP_SAVED')
