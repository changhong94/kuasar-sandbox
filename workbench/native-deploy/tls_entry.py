"""Dedicated allowlisted TLS stream entry; backend keeps its own bearer auth."""
import asyncio
import json
import os
import socket
import ssl
from pathlib import Path

async def serve(config):
    async def pump(reader, writer):
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()

    async def forward(reader, writer):
        upstream = None
        tasks = set()
        try:
            if writer.get_extra_info('peername')[0] not in config['allowed_clients']:
                return
            writer.get_extra_info('socket').setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            backend, upstream = await asyncio.wait_for(
                asyncio.open_connection('127.0.0.1', config['port']), 5)
            tasks = {asyncio.create_task(pump(reader, upstream)),
                     asyncio.create_task(pump(backend, writer))}
            done, _ = await asyncio.wait(tasks, timeout=180, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (OSError, ConnectionError, asyncio.TimeoutError):
            pass
        finally:
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if upstream:
                upstream.close()
            writer.close()

    root = Path(os.environ['FORK2_DIRECT_CONFIG'])
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(root/'server.crt', root/'server.key')
    server = await asyncio.start_server(forward, config['listen_ip'], config['port'],
                                       ssl=tls, backlog=128, ssl_handshake_timeout=10)
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    asyncio.run(serve(json.loads((Path(os.environ['FORK2_DIRECT_CONFIG'])/'network.json').read_text())))
