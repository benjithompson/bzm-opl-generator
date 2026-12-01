import molotov


@molotov.scenario(weight=100)
async def home(session):
    async with session.get("https://blazedemo.com/") as resp:
        assert resp.status == 200
