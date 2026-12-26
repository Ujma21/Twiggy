import contextlib,inspect
from fastapi import FastAPI,Header,Body
from fastapi.responses import JSONResponse,FileResponse
from mcp.server.fastmcp import FastMCP,Context
import core,agent
TOOLS={"search_restaurants":"Find open restaurants in the user's city with allowed dishes","get_menu":"List a restaurant's dishes allowed for this user",
"add_to_cart":"Change a dish quantity (negative removes)","view_cart":"Show cart and total","preview_order":"Validate cart and get a confirmation_id; does not order",
"place_order":"Order only after the user explicitly confirms the preview","track_order":"Get order status","cancel_order":"Cancel an order not yet being prepared"}
mcp=FastMCP("twiggy",stateless_http=True,json_response=True)
def token(h): return (h or "").removeprefix("Bearer ")
def tool(name):
    f=getattr(core,name); params=list(inspect.signature(f).parameters.values())[1:]
    def w(ctx:Context,**k): return f(token(ctx.request_context.request.headers.get("authorization")),**k)
    types={"max_price":int,"max_eta":int,"min_rating":float,"min_spice":int,"quantity":int,"confirm_high_value":bool}
    ps=[p.replace(annotation=types.get(p.name,str) if p.default is not None else types.get(p.name,str)|None) for p in params]
    w.__signature__=inspect.Signature([inspect.Parameter("ctx",1,annotation=Context),*ps],return_annotation=dict)
    w.__annotations__={"ctx":Context,**{p.name:p.annotation for p in ps},"return":dict}
    mcp.add_tool(w,name=name,description=TOOLS[name])
for n in TOOLS: tool(n)
sub=mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def life(app):
    async with mcp.session_manager.run(): yield
app=FastAPI(lifespan=life)
@app.exception_handler(core.Err)
async def err(r,e): return JSONResponse({"error":str(e)},401 if str(e)=="unauthorized" else 400)
@app.middleware("http")
async def auth(req,call):
    if req.url.path.startswith("/mcp"):
        try: core.user(token(req.headers.get("authorization")))
        except core.Err: return JSONResponse({"error":"unauthorized"},401)
    return await call(req)
@app.post("/api/eval/token")
def new(b:dict=Body(...)):
    try: return {"token":core.new_user(**b)}
    except (TypeError,AttributeError): raise core.Err("bad request")
@app.post("/api/tools/{name}")
def rest(name:str,args:dict=Body(default={}),authorization:str=Header("")):
    t=token(authorization); core.user(t)
    if name not in TOOLS: raise core.Err("unknown tool")
    try: return getattr(core,name)(t,**args)
    except (TypeError,AttributeError,ValueError): raise core.Err("bad arguments")
@app.get("/api/restaurants/{restaurant_id}")
def restaurant_details(restaurant_id:str,authorization:str=Header("")):
    p,_,_=core.user(token(authorization)); r=core.R.get(restaurant_id)
    if not r or r["city"]!=p["city"]: raise core.Err("restaurant not found")
    return {k:r[k] for k in ("id","name","city","cuisine","rating","open_hours","is_open","price_band")}|{"open_now":core.is_open(r)}
@app.post("/api/agent/chat")
async def agent_chat(b:dict=Body(...),authorization:str=Header("")):
    t=token(authorization); core.user(t)
    if not isinstance(b.get("message"),str) or not b["message"].strip(): raise core.Err("message required")
    return await agent.run(t,b["message"].strip())
@app.get("/")
def home(): return FileResponse("static/index.html")
app.mount("/",sub)
