"""The solo equivalent of the WebSocket loop, inside a browser worker."""

import json

from coupbot.model import NumpyCritic, NumpyPolicy
from coupbot.server.rooms import Brain, Room, RoomError


class Solo:
    def __init__(self, settings):
        brain = Brain(NumpyPolicy.load("policy.npz"), NumpyCritic.load("policy-critic.npz"))
        game = settings["game"]
        self.room = Room("SOLO", {game: brain})
        self.room.set_game(game, **settings["cast"])
        self.human = self.room.join(settings["name"])
        self.human.connections = 1
        self.room.set_bots(settings["count"])

    def handle(self, message):
        room, kind = self.room, message["type"]
        if kind == "start":
            room.start()
        elif kind == "advice":
            room.set_advice(message["on"])
        elif kind == "speed":
            room.set_speed(message["to"])
        elif kind == "act":
            room.reply(0, message["action"], message["window"])
        elif kind == "bot" and room.phase == "playing" and room.controlled_by_bot(room.actor):
            room.apply(room.bot_action())
        elif kind == "skip" and room.phase == "playing" and not room.people_left():
            while room.phase == "playing":
                room.apply(room.bot_action())
        # A challenge may have been submitted while another player had priority.
        room.advance()
        return {"type": "view", **room.view(self.human)}

    def dispatch(self, raw):
        # JSON is internal to the Python/JS bridge. It preserves nulls and
        # avoids leaking PyProxies into the structured-clone worker protocol.
        try:
            return json.dumps(self.handle(json.loads(raw)))
        except RoomError as error:
            return json.dumps({"type": "error", "message": str(error)})


def connect(settings):
    return Solo(json.loads(settings)).dispatch
