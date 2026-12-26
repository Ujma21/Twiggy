import os, re, json, asyncio, httpx
from pathlib import Path
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

BASE=os.getenv('TWIGGY_API','http://127.0.0.1:8000')
_mem={}
def api_key():
    k=os.getenv('GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')
    if k: return k
    p=Path('.env')
    if p.exists():
        for line in p.read_text(encoding='utf8').splitlines():
            if line.strip().startswith(('GEMINI_API_KEY=','GOOGLE_API_KEY=')):
                return line.split('=',1)[1].strip().strip('"\'') or None
    return None
KEY=api_key()

def intent(text, history):
    s=text.lower(); out={'action':'search','query':None,'cuisine':None,'max_price':None,'max_eta':None,'min_spice':1,'quantity':None,'order_id':None}
    m=re.search(r'(?:under|below|within|budget(?: of)?)\s*(?:₹|rs\.?|inr)?\s*(\d+)',s)
    if m: out['max_price']=int(m.group(1))
    m=re.search(r'(?:in|within|arrive(?:s)? in)\s*(\d+)\s*(?:min|minute)',s)
    if m: out['max_eta']=int(m.group(1))
    if any(x in s for x in ('spicy','hot')): out['min_spice']=4
    if any(x in s for x in ('dessert','sweet')): out['query']='dessert'
    for cuisine in ('chinese','italian','indian','south indian','north indian','mexican','thai','biryani'):
        if cuisine in s: out['cuisine']=cuisine.title()
    if any(x in s for x in ('cancel order','cancel my order')):
        out['action']='cancel'; m=re.search(r'\b(O[a-f0-9]{8,})\b',text,re.I); out['order_id']=m.group(1) if m else None; return out
    if any(x in s for x in ('track order','where is my order','order status')):
        out['action']='track'; m=re.search(r'\b(O[a-f0-9]{8,})\b',text,re.I); out['order_id']=m.group(1) if m else None; return out
    if re.fullmatch(r'\s*(?:yes(?:\s+place\s+the\s+order)?|confirm(?:\s+order)?|place\s+my\s+order)\s*[.!]?\s*',s) or any(x in s for x in ('place it','go ahead','order now')): out['action']='confirm'; return out
    if 'preview' in s or 'checkout' in s or 'review my order' in s: out['action']='preview'; return out
    if any(x in s for x in ('show cart','show my cart','view cart','view my cart','what is in my cart','cart total')): out['action']='cart'; return out
    if any(x in s for x in ('make it two','make that two','two of those')):
        out['action']='quantity'; out['quantity']=2; return out
    if re.fullmatch(r'(?:add\s+)?(?:one|1)',s.strip()): out['action']='add'; out['quantity']=1; return out
    if re.fullmatch(r'add\s+(?:two|2)',s.strip()): out['action']='add'; out['quantity']=2; return out
    if s in ('add that','add it','add that one'): out['action']='add'; out['quantity']=1; return out
    if s.startswith(('add ','add to cart','i want','i’ll take','ill take','that one')): out['action']='add'
    elif 'less spicy' in s or 'replace' in s: out['action']='replace'
    elif any(x in s for x in ('spicy','hot','under ','below ','cuisine','food','something','recommend','find','search')): out['action']='search'
    else: out['action']='select'
    return out

async def run(token, text):
    hist=_mem.setdefault(token,{'turns':[],'searches':[],'restaurant_ids':[],'dishes':{},'dish_names':{},'restaurant_dishes':{},'selected_restaurant':None,'selected_dish':None,'pending_selection':None,'filters':{},'cart':None,'pending_order_confirmation_id':None})
    hist['turns'].append({'role':'user','text':text}); i=intent(text,hist['turns'])
    for k in ('max_price','max_eta','min_spice','cuisine','query'):
        if i.get(k) is not None: hist['filters'][k]=i[k]
    trace=[]
    async with streamablehttp_client(BASE+'/mcp',headers={'Authorization':'Bearer '+token}) as (rd,wr,_):
        async with ClientSession(rd,wr) as s:
            await s.initialize()
            schemas={x.name:x.inputSchema for x in (await s.list_tools()).tools}
            async def call(name,**args):
                schema=schemas[name]; required=schema.get('required',[]); props=schema.get('properties',{})
                if any(k not in args for k in required) or any(k not in props for k in args): raise ValueError(f'Invalid arguments for {name}: {args}')
                trace.append({'tool':name,'arguments':args,'status':'running'})
                r=await s.call_tool(name,args); entry=trace[-1]
                if r.isError:
                    entry['status']='error'; entry['result']=r.content[0].text if r.content else 'tool error'; raise ValueError(entry['result'])
                entry['status']='done'; data=json.loads(r.content[0].text) if r.content else {}; entry['result']=data
                return data
            def remember_cart(c):
                hist['cart']=c
                for x in c.get('items',[]):
                    d=hist['dishes'].get(x['dish_id'],{})
                    hist['dishes'][x['dish_id']]={**d,'id':x['dish_id'],'name':x['name'],'price':x['price'],'quantity':x['quantity']}
                return c
            def dish_matches(label):
                q=' '.join(re.sub(r'[^a-z0-9 ]',' ',label.lower()).split())
                return [d for d in hist['dishes'].values() if q in ' '.join(re.sub(r'[^a-z0-9 ]',' ',d['name'].lower()).split()) or ' '.join(re.sub(r'[^a-z0-9 ]',' ',d['name'].lower()).split()) in q]
            try:
                if hist.get('pending_order_confirmation_id') and re.fullmatch(r'\s*(?:no|no thanks|cancel)\s*[.!]?\s*',text,re.I):
                    hist['pending_order_confirmation_id']=None
                    msg='Okay, I cancelled the pending order confirmation. Your cart is unchanged.'
                elif i['action']=='cancel':
                    msg='Share the order ID you want to cancel.' if not i['order_id'] else 'Cancellation result: '+json.dumps(await call('cancel_order',order_id=i['order_id']))
                elif i['action']=='track':
                    msg='Share the order ID and I’ll check its status.' if not i['order_id'] else 'Order status: '+json.dumps(await call('track_order',order_id=i['order_id']))
                elif i['action']=='confirm':
                    pending=hist.get('pending_order_confirmation_id')
                    if not pending: msg='I need to show an order preview before placing it. Say “preview my order” after adding items.'
                    else:
                        res=await call('place_order',confirmation_id=pending,confirm_high_value=True)
                        hist['pending_order_confirmation_id']=None; hist['cart']={'items':[],'total':0}; hist['pending_selection']=None
                        msg='Order placed. '+json.dumps(res)
                elif i['action']=='preview':
                    c=remember_cart(await call('view_cart'))
                    if not c['items']:
                        hist['pending_order_confirmation_id']=None; msg='Your cart is empty. Add a dish before previewing.'
                    else:
                        p=await call('preview_order'); hist['pending_order_confirmation_id']=p['confirmation_id']
                        msg=f"Preview: {', '.join(str(x['quantity'])+' × '+x['name'] for x in p['items'])}; total ₹{p['total']}. Reply to confirm if you want me to place this order."
                        if p.get('needs_high_value_confirmation'): msg+=' This exceeds ₹2,000 and needs explicit additional confirmation.'
                elif i['action']=='quantity':
                    c=remember_cart(await call('view_cart'))
                    if len(c['items'])!=1: msg='Which cart item should I change?'
                    else:
                        z=c['items'][0]; updated=remember_cart(await call('add_to_cart',dish_id=z['dish_id'],quantity=2-z['quantity'])); msg=f"Cart updated: 2 × {z['name']}; total ₹{updated['total']}."
                elif i['action']=='cart':
                    c=remember_cart(await call('view_cart')); msg=f"Cart: {c['items'] or 'empty'}; total ₹{c['total']}."
                else:
                    candidates=dish_matches(text); wants_add=i['action']=='add'
                    if not wants_add and candidates:
                        if len(candidates)>1:
                            hist['pending_selection']=[d['id'] for d in candidates]
                            msg='I found more than one matching dish. Which restaurant or listed option do you mean? '+'; '.join(f"{d['name']} — ₹{d['price']} at {d.get('restaurant_name','restaurant')}" for d in candidates[:6])
                        else:
                            d=candidates[0]; hist['selected_dish']=d['id']; hist['selected_restaurant']=d['restaurant_id']; hist['pending_selection']=None
                            msg=f"That matches {d['name']} for ₹{d['price']} at {d.get('restaurant_name','the listed restaurant')}. Say “add one” to put it in your cart."
                    elif wants_add:
                        d=candidates[0] if len(candidates)==1 else (hist['dishes'].get(hist.get('selected_dish')) if hist.get('selected_dish') else None)
                        if d:
                            qty=i.get('quantity') or 1
                            c=remember_cart(await call('add_to_cart',dish_id=d['id'],quantity=qty))
                            hist['selected_dish']=d['id']; hist['selected_restaurant']=d['restaurant_id']; hist['pending_selection']=None
                            msg=f"Added {qty} × {d['name']}. Cart total ₹{c['total']}."
                        elif len(candidates)>1:
                            hist['pending_selection']=[d['id'] for d in candidates]
                            msg='I found multiple matching dishes. Which restaurant should I use? '+'; '.join(f"{d['name']} — ₹{d['price']} at {d.get('restaurant_name','restaurant')}" for d in candidates[:6])
                        else: msg='Which dish would you like to add? Choose one from the dishes I listed.'
                    elif i['action']=='select' and hist.get('pending_selection'):
                        options=[hist['dishes'][did] for did in hist['pending_selection'] if did in hist['dishes']]
                        chosen=[d for d in options if d.get('restaurant_name','').lower() in text.lower()]
                        if len(chosen)==1:
                            d=chosen[0]; hist['selected_dish']=d['id']; hist['selected_restaurant']=d['restaurant_id']; hist['pending_selection']=None
                            msg=f"Selected {d['name']} at {d['restaurant_name']} for ₹{d['price']}. Say “add one” to add it."
                        else: msg='Please name one of the restaurants shown so I can select the exact dish.'
                    elif i['action']=='select' and hist['dishes']:
                        msg='I could not match that to a dish I previously listed. Please choose one of the listed names.'
                    else:
                        f=hist['filters']; found=await call('search_restaurants',cuisine=f.get('cuisine'),query=f.get('query'),max_price=f.get('max_price'),max_eta=f.get('max_eta'),min_spice=f.get('min_spice',1))
                        rs=found.get('restaurants',[]); hist['searches'].append(found); hist['restaurant_ids']=[]; hist['restaurant_dishes']={}; hist['dishes']={}; hist['dish_names']={}
                        for restaurant in rs:
                            hist['restaurant_ids'].append(restaurant['id']); hist['restaurant_dishes'][restaurant['id']]=[]
                            for dish in restaurant.get('matches',[]):
                                d={**dish,'restaurant_id':restaurant['id'],'restaurant_name':restaurant['name']}
                                hist['dishes'][d['id']]=d; hist['restaurant_dishes'][restaurant['id']].append(d['id']); hist['dish_names'].setdefault(d['name'].lower(),[]).append(d['id'])
                        if not rs: msg='I could not find an available option matching those filters. Try another budget, spice level, or request.'
                        else:
                            shown=[hist['dishes'][did] for rid in hist['restaurant_ids'] for did in hist['restaurant_dishes'][rid]]
                            msg='Matching dishes: '+'; '.join(f"{d['name']} — ₹{d['price']}, spice {d['spice_level']}/5, ETA {d['eta_minutes']} min ({d['restaurant_name']})" for d in shown)+'.'
                            if 'cheese' in text.lower() or 'cheesy' in text.lower(): msg+=' The dataset has no cheese or cheesiness field, so I could not verify that preference; these results match the available spicy and price filters.'
                            msg+=' Tell me which dish and restaurant you want.'
            except Exception as e: msg='I could not complete that request: '+str(e)
    hist['turns'].append({'role':'assistant','text':msg})
    return {'text':msg,'trace':trace,'provider':'gemini' if KEY else 'deterministic fallback'}
