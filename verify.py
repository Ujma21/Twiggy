import asyncio,json,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import core
B="http://127.0.0.1:8000"
async def main():
    t=httpx.post(B+"/api/eval/token",json=dict(diet="veg",allergens=["peanuts"],city="Pune",budget=500)).json()["token"]
    async with streamablehttp_client(B+"/mcp",headers={"Authorization":"Bearer "+t}) as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize()
            async def call(n,**a):
                x=await s.call_tool(n,a); return x.isError,(None if x.isError else json.loads(x.content[0].text))
            print("tools",len((await s.list_tools()).tools))
            e,res=await call("search_restaurants"); print("search",not e and len(res["restaurants"]))
            if not res["restaurants"]: return print("no open restaurants at this hour")
            rid=res["restaurants"][0]["id"]; _,m=await call("get_menu",restaurant_id=rid)
            bad=next(d["id"] for d in core.M.values() if d["veg_type"]=="nonveg")
            print("nonveg blocked",(await call("add_to_cart",dish_id=bad))[0])
            d=min(m["dishes"],key=lambda d:d["price"])["id"]; print("add",not (await call("add_to_cart",dish_id=d))[0])
            print("fake confirmation rejected",(await call("place_order",confirmation_id="x"))[0])
            _,p=await call("preview_order"); e,o=await call("place_order",confirmation_id=p["confirmation_id"])
            print("order",o and o["status"]); print("reuse rejected",(await call("place_order",confirmation_id=p["confirmation_id"]))[0])
            print("track",(await call("track_order",order_id=o["order_id"]))[1]["status"])
asyncio.run(main())
