import asyncio

import chainlit as cl


@cl.on_message
async def send(message: cl.Message):
    reply = cl.Message(content="")
    for token in ("Demo ", "reply: ", message.content):
        await asyncio.sleep(0.2)
        await reply.stream_token(token)
    await reply.update()
