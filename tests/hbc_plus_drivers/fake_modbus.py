"""A small Modbus TCP server for the tests: holding and input registers in dicts, every write logged."""
from __future__ import annotations

import asyncio
import struct


class FakeModbusServer:
    def __init__(self) -> None:
        self.holding: dict[int, int] = {}
        self.inputs: dict[int, int] = {}
        self.writes: list[tuple[int, list[int]]] = []
        self.down = False                   # True: every request gets no answer (connection closed)
        self._server: asyncio.base_events.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()
        self.port = 0

    async def start(self) -> int:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self.port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            for w in list(self._writers):         # the driver keeps its connection open: close it from this side
                w.close()
            await self._server.wait_closed()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)
        try:
            while True:
                head = await reader.readexactly(7)
                tid, proto, length, unit = struct.unpack(">HHHB", head)
                pdu = await reader.readexactly(length - 1)
                if self.down:
                    break
                fc = pdu[0]
                if fc in (3, 4):
                    addr, count = struct.unpack(">HH", pdu[1:5])
                    bank = self.holding if fc == 3 else self.inputs
                    regs = [bank.get(addr + k, 0) & 0xFFFF for k in range(count)]
                    body = bytes([fc, 2 * count]) + struct.pack(f">{count}H", *regs)
                elif fc == 6:
                    addr, value = struct.unpack(">HH", pdu[1:5])
                    self.holding[addr] = value
                    self.writes.append((addr, [value]))
                    body = pdu[:5]
                elif fc == 16:
                    addr, count, _n = struct.unpack(">HHB", pdu[1:6])
                    values = list(struct.unpack(f">{count}H", pdu[6:6 + 2 * count]))
                    for k, v in enumerate(values):
                        self.holding[addr + k] = v
                    self.writes.append((addr, values))
                    body = bytes([fc]) + struct.pack(">HH", addr, count)
                else:
                    body = bytes([fc | 0x80, 1])
                writer.write(struct.pack(">HHHB", tid, proto, len(body) + 1, unit) + body)
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()


def marstek_e_v12(server: FakeModbusServer, soc: int = 55, power: int = -300) -> None:
    """A Marstek Venus E v1/v2 as HomePower's driver reads it (drivers/marstek.py)."""
    h = server.holding
    h[32104] = soc
    v = power & 0xFFFFFFFF
    h[32102], h[32103] = v >> 16, v & 0xFFFF
    h[32202], h[32203] = 0, 280
    h[32105] = 5120                         # rated energy, Wh
    for k, ch in enumerate("VenusE-test".ljust(20, "\0")[:20:2]):
        h[31000 + k] = (ord(ch) << 8)
    h[42000] = 0x55BB                       # RS485 control off: the battery's own mode
