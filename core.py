import json,math,secrets,sqlite3,threading,time,functools,datetime as dt
D=lambda n:json.load(open(f"data/{n}.json"))
R={r["id"]:r for r in D("restaurants")}; M={d["id"]:d for d in D("dishes")}
db=sqlite3.connect("twiggy.db",check_same_thread=False,isolation_level=None); L=threading.RLock()
db.executescript("""create table if not exists users(token primary key,p,cart,ver int);
create table if not exists conf(id primary key,u,ver int,total int,exp real,used int);
create table if not exists orders(id primary key,u,body,at real,cancelled int);""")
class Err(Exception): pass
def q(s,*a): return db.execute(s,a).fetchone()
def locked(f):
    @functools.wraps(f)
    def w(*a,**k):
        with L: return f(*a,**k)
    return w
norm=lambda a:a.strip().lower().rstrip("s")
@locked
def new_user(diet,allergens,city,budget=500):
    if diet not in("veg","jain","eggetarian","nonveg") or budget<=0: raise Err("invalid diet or budget")
    if city not in{r["city"] for r in R.values()}: raise Err("unknown city")
    t=secrets.token_urlsafe(24)
    p=dict(diet=diet,allergens=[norm(a) for a in allergens],city=city,budget=budget)
    db.execute("insert into users values(?,?,?,0)",(t,json.dumps(p),"{}")); return t
def user(t):
    r=q("select p,cart,ver from users where token=?",t)
    if not r: raise Err("unauthorized")
    return json.loads(r[0]),json.loads(r[1]),r[2]
def allowed(p,d):
    ok={"veg":["veg"],"jain":["veg"],"eggetarian":["veg","egg"],"nonveg":["veg","egg","nonveg"]}[p["diet"]]
    if d.get("veg_type") not in ok or (p["diet"]=="jain" and d.get("jain_friendly") is not True): return False
    if not p["allergens"]: return True
    a=d.get("allergens")
    return isinstance(a,list) and not {norm(x) for x in a}&set(p["allergens"])
def is_open(r):
    if r.get("is_open") is not True: return False
    now=dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30))).strftime("%H:%M")
    a,b=r["open_hours"].split("-")
    return a<=now<b if a<b else now>=a or now<b
def eta(r,prep):
    c=[x for x in R.values() if x["city"]==r["city"]]
    lat=sum(x["lat"] for x in c)/len(c); lng=sum(x["lng"] for x in c)/len(c)
    km=111*math.hypot(r["lat"]-lat,(r["lng"]-lng)*math.cos(math.radians(lat)))
    return round(prep+km*3)
def search_restaurants(t,cuisine=None,query=None,max_price=None,min_rating=0,max_eta=None,min_spice=1):
    p=user(t)[0]; out=[]
    for r in R.values():
        if r["city"]!=p["city"] or not is_open(r) or r["rating"]<min_rating: continue
        if cuisine and cuisine.lower()!=r["cuisine"].lower(): continue
        ds=[d for d in get_menu(t,r["id"])["dishes"] if (not query or query.lower() in d["name"].lower())
            and d["price"]<=(max_price or p["budget"]) and d["spice_level"]>=min_spice and (not max_eta or d["eta_minutes"]<=max_eta)]
        if ds: out.append(dict(id=r["id"],name=r["name"],cuisine=r["cuisine"],rating=r["rating"],matches=sorted(ds,key=lambda d:-d["rating"])[:3]))
    return {"restaurants":sorted(out,key=lambda r:-r["rating"])[:8]}
def get_menu(t,restaurant_id):
    p=user(t)[0]; r=R.get(restaurant_id)
    if not r: raise Err("unknown restaurant")
    return {"restaurant":r["name"],"open":is_open(r),"dishes":[{**d,"eta_minutes":eta(r,d["prep_minutes"])} for d in M.values() if d["restaurant_id"]==restaurant_id and allowed(p,d)]}
def view_cart(t):
    p,c,v=user(t)
    items=[dict(dish_id=i,name=M[i]["name"],price=M[i]["price"],quantity=n) for i,n in c.items()]
    return {"items":items,"total":sum(x["price"]*x["quantity"] for x in items),"budget":p["budget"],"version":v}
@locked
def add_to_cart(t,dish_id,quantity=1):
    p,c,v=user(t); d=M.get(dish_id)
    if not d or not quantity or abs(quantity)>50: raise Err("invalid dish or quantity")
    n=c.get(dish_id,0)+quantity
    if n<0: raise Err("quantity below zero")
    if quantity>0:
        r=R[d["restaurant_id"]]
        if not allowed(p,d): raise Err("blocked by diet or allergen restriction")
        if r["city"]!=p["city"] or not is_open(r): raise Err("restaurant unavailable")
        if any(M[i]["restaurant_id"]!=r["id"] for i in c): raise Err("cart holds another restaurant; remove those items first")
        if sum(M[i]["price"]*k for i,k in c.items())+d["price"]*quantity>p["budget"]: raise Err("exceeds budget")
    c[dish_id]=n; c={i:k for i,k in c.items() if k}
    db.execute("update users set cart=?,ver=? where token=?",(json.dumps(c),v+1,t)); return view_cart(t)
def check(t):
    p=user(t)[0]; c=view_cart(t)
    if not c["items"]: raise Err("cart is empty")
    for x in c["items"]:
        d=M[x["dish_id"]]
        if not allowed(p,d) or not is_open(R[d["restaurant_id"]]): raise Err("item or restaurant no longer allowed")
    if c["total"]>p["budget"]: raise Err("exceeds budget")
    return c
@locked
def preview_order(t):
    c=check(t); i=secrets.token_urlsafe(12)
    db.execute("insert into conf values(?,?,?,?,?,0)",(i,t,c["version"],c["total"],time.time()+600))
    return {**c,"confirmation_id":i,"expires_in_seconds":600,"needs_high_value_confirmation":c["total"]>2000}
@locked
def place_order(t,confirmation_id,confirm_high_value=False):
    c=check(t); x=q("select u,ver,total,exp,used from conf where id=?",confirmation_id)
    if not x or x[0]!=t or x[1]!=c["version"] or x[2]!=c["total"] or x[3]<time.time() or x[4]: raise Err("invalid, expired or used confirmation; preview again")
    if c["total"]>2000 and not confirm_high_value: raise Err("orders over 2000 need extra user confirmation")
    o="O"+secrets.token_hex(6); db.execute("begin")
    db.execute("update conf set used=1 where id=?",(confirmation_id,))
    db.execute("insert into orders values(?,?,?,?,0)",(o,t,json.dumps(c),time.time()))
    db.execute("update users set cart='{}',ver=ver+1 where token=?",(t,)); db.execute("commit")
    return track_order(t,o)
def track_order(t,order_id):
    x=q("select body,at,cancelled from orders where id=? and u=?",order_id,t)
    if not x: raise Err("order not found")
    s=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
    return {"order_id":order_id,"status":"CANCELLED" if x[2] else s[min(int((time.time()-x[1])//60),4)],"total":json.loads(x[0])["total"]}
@locked
def cancel_order(t,order_id):
    if track_order(t,order_id)["status"] not in("PLACED","ACCEPTED"): raise Err("too late to cancel")
    db.execute("update orders set cancelled=1 where id=? and u=?",(order_id,t)); return track_order(t,order_id)
