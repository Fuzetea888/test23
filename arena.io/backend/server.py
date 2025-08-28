from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from motor.motor_asyncio import AsyncIOMotorClient
from typing import List, Dict, Optional
import os
import json
import asyncio
import math
import random
import uuid
from datetime import datetime, timezone
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = FastAPI()

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB setup
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017/battleio")
client = AsyncIOMotorClient(MONGO_URL)
db = client.battleio

# Game state
class Player(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    username: str
    x: float = 400
    y: float = 300
    health: int = 100
    money: float = 0.0
    kills: int = 0
    is_alive: bool = True
    weapon: str = "pistol"
    room_id: str
    is_creator: bool = False
    websocket: Optional[WebSocket] = None

    class Config:
        arbitrary_types_allowed = True

class GameRoom(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    mode: str  # "free" or "paid"
    entry_fee: float = 0.0
    max_players: int = 20
    map_size: str = "medium"  # "small", "medium", "large"
    game_duration: int = 300  # seconds
    min_players_to_start: int = 2
    players: Dict[str, Player] = {}
    is_active: bool = True
    started: bool = False
    creator_username: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ConnectionManager:
    def __init__(self):
        self.rooms: Dict[str, GameRoom] = {}
        self.player_connections: Dict[str, WebSocket] = {}
        self.user_rooms: Dict[str, str] = {}  # Track user's active rooms

    async def connect(self, websocket: WebSocket, player_id: str):
        await websocket.accept()
        self.player_connections[player_id] = websocket

    def disconnect(self, player_id: str):
        if player_id in self.player_connections:
            del self.player_connections[player_id]

    async def send_to_player(self, player_id: str, message: dict):
        if player_id in self.player_connections:
            try:
                await self.player_connections[player_id].send_text(json.dumps(message))
            except:
                self.disconnect(player_id)

    async def broadcast_to_room(self, room_id: str, message: dict):
        if room_id in self.rooms:
            room = self.rooms[room_id]
            for player_id in room.players:
                await self.send_to_player(player_id, message)

    def create_room(self, name: str, mode: str, creator_username: str, 
                   entry_fee: float = 0.0, max_players: int = 20, 
                   map_size: str = "medium", game_duration: int = 300,
                   min_players_to_start: int = 2) -> GameRoom:
        
        # Check if user already has an active room
        if creator_username in self.user_rooms:
            existing_room_id = self.user_rooms[creator_username]
            if existing_room_id in self.rooms:
                raise HTTPException(status_code=400, detail="You already have an active room")
        
        room = GameRoom(
            name=name, 
            mode=mode, 
            entry_fee=entry_fee,
            max_players=max_players,
            map_size=map_size,
            game_duration=game_duration,
            min_players_to_start=min_players_to_start,
            creator_username=creator_username
        )
        self.rooms[room.id] = room
        self.user_rooms[creator_username] = room.id
        return room

    def join_room(self, room_id: str, player: Player) -> bool:
        if room_id in self.rooms:
            room = self.rooms[room_id]
            if len(room.players) < room.max_players and not room.started:
                # Check if this is the room creator
                if player.username == room.creator_username:
                    player.is_creator = True
                room.players[player.id] = player
                return True
        return False

    def remove_player_from_room(self, room_id: str, player_id: str):
        if room_id in self.rooms:
            room = self.rooms[room_id]
            if player_id in room.players:
                player = room.players[player_id]
                del room.players[player_id]
                
                # If creator left, delete the room
                if player.is_creator:
                    if room.creator_username in self.user_rooms:
                        del self.user_rooms[room.creator_username]
                    del self.rooms[room_id]
                elif len(room.players) == 0:
                    if room.creator_username in self.user_rooms:
                        del self.user_rooms[room.creator_username]
                    del self.rooms[room_id]

    def update_room_settings(self, room_id: str, player_id: str, settings: dict) -> bool:
        if room_id in self.rooms:
            room = self.rooms[room_id]
            if player_id in room.players and room.players[player_id].is_creator and not room.started:
                if "max_players" in settings:
                    room.max_players = max(2, min(50, settings["max_players"]))
                if "map_size" in settings:
                    room.map_size = settings["map_size"]
                if "game_duration" in settings:
                    room.game_duration = max(60, min(1800, settings["game_duration"]))
                if "min_players_to_start" in settings:
                    room.min_players_to_start = max(1, min(room.max_players, settings["min_players_to_start"]))
                return True
        return False

manager = ConnectionManager()

# Game mechanics
class GameEngine:
    @staticmethod
    def calculate_distance(x1, y1, x2, y2):
        return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)

    @staticmethod
    def handle_collision(player1: Player, player2: Player) -> bool:
        distance = GameEngine.calculate_distance(player1.x, player1.y, player2.x, player2.y)
        return distance < 30  # Player radius

    @staticmethod
    def handle_bullet_hit(shooter: Player, target: Player, damage: int = 25) -> bool:
        if not target.is_alive:
            return False
        
        target.health -= damage
        if target.health <= 0:
            target.is_alive = False
            shooter.kills += 1
            # Transfer money from killed player to killer
            if target.money > 0:
                transfer_amount = target.money * 0.8  # Killer gets 80% of victim's money
                shooter.money += transfer_amount
                target.money = 0
            return True  # Player killed
        return False  # Player hit but not killed

    @staticmethod
    async def update_game_state(room: GameRoom):
        if not room.is_active:
            return

        # Check win conditions
        alive_players = [p for p in room.players.values() if p.is_alive]
        
        if len(alive_players) <= 1 and room.started:
            # Game over
            winner = alive_players[0] if alive_players else None
            await manager.broadcast_to_room(room.id, {
                "type": "game_over",
                "winner": winner.username if winner else None,
                "final_standings": [
                    {"username": p.username, "kills": p.kills, "money": p.money}
                    for p in sorted(room.players.values(), key=lambda x: x.kills, reverse=True)
                ]
            })
            room.is_active = False

        # Broadcast game state
        game_state = {
            "type": "game_state",
            "players": [
                {
                    "id": p.id,
                    "username": p.username,
                    "x": p.x,
                    "y": p.y,
                    "health": p.health,
                    "money": p.money,
                    "kills": p.kills,
                    "is_alive": p.is_alive,
                    "is_creator": p.is_creator
                }
                for p in room.players.values()
            ]
        }
        await manager.broadcast_to_room(room.id, game_state)

# API Endpoints
@app.post("/api/rooms")
async def create_room(name: str, mode: str, creator_username: str, 
                     entry_fee: float = 0.0, max_players: int = 20,
                     map_size: str = "medium", game_duration: int = 300,
                     min_players_to_start: int = 2):
    if mode not in ["free", "paid"]:
        raise HTTPException(status_code=400, detail="Invalid game mode")
    
    try:
        room = manager.create_room(
            name, mode, creator_username, entry_fee, 
            max_players, map_size, game_duration, min_players_to_start
        )
        
        # Save room to database
        room_data = {
            "id": room.id,
            "name": room.name,
            "mode": room.mode,
            "entry_fee": room.entry_fee,
            "max_players": room.max_players,
            "map_size": room.map_size,
            "game_duration": room.game_duration,
            "min_players_to_start": room.min_players_to_start,
            "creator_username": room.creator_username,
            "created_at": room.created_at.isoformat()
        }
        await db.rooms.insert_one(room_data)
        
        return {"room_id": room.id, "message": "Room created successfully"}
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/rooms")
async def get_rooms():
    return {
        "rooms": [
            {
                "id": room.id,
                "name": room.name,
                "mode": room.mode,
                "entry_fee": room.entry_fee,
                "players": len(room.players),
                "max_players": room.max_players,
                "map_size": room.map_size,
                "game_duration": room.game_duration,
                "min_players_to_start": room.min_players_to_start,
                "creator": room.creator_username,
                "started": room.started
            }
            for room in manager.rooms.values()
            if room.is_active and not room.started
        ]
    }

@app.post("/api/join-room")
async def join_room(room_id: str, username: str):
    if room_id not in manager.rooms:
        raise HTTPException(status_code=404, detail="Room not found")
    
    room = manager.rooms[room_id]
    if len(room.players) >= room.max_players:
        raise HTTPException(status_code=400, detail="Room is full")
    
    if room.started:
        raise HTTPException(status_code=400, detail="Game already started")
    
    # Create player
    player = Player(
        username=username,
        x=random.randint(50, 750),
        y=random.randint(50, 550),
        money=room.entry_fee if room.mode == "paid" else 0.0,
        room_id=room_id
    )
    
    if manager.join_room(room_id, player):
        # Save player to database
        player_data = {
            "id": player.id,
            "username": player.username,
            "room_id": room_id,
            "is_creator": player.is_creator,
            "joined_at": datetime.now(timezone.utc).isoformat()
        }
        await db.players.insert_one(player_data)
        
        return {"player_id": player.id, "is_creator": player.is_creator, "message": "Joined room successfully"}
    else:
        raise HTTPException(status_code=400, detail="Failed to join room")

@app.post("/api/update-room-settings")
async def update_room_settings(room_id: str, player_id: str, max_players: int = None, 
                              map_size: str = None, game_duration: int = None,
                              min_players_to_start: int = None):
    if room_id not in manager.rooms:
        raise HTTPException(status_code=404, detail="Room not found")
    
    settings = {}
    if max_players is not None:
        settings["max_players"] = max_players
    if map_size is not None:
        settings["map_size"] = map_size
    if game_duration is not None:
        settings["game_duration"] = game_duration
    if min_players_to_start is not None:
        settings["min_players_to_start"] = min_players_to_start
    
    if manager.update_room_settings(room_id, player_id, settings):
        # Notify all players about settings change
        room = manager.rooms[room_id]
        await manager.broadcast_to_room(room_id, {
            "type": "room_settings_updated",
            "settings": {
                "max_players": room.max_players,
                "map_size": room.map_size,
                "game_duration": room.game_duration,
                "min_players_to_start": room.min_players_to_start
            }
        })
        return {"message": "Room settings updated successfully"}
    else:
        raise HTTPException(status_code=403, detail="Only room creator can update settings")

@app.post("/api/start-game/{room_id}")
async def start_game(room_id: str, player_id: str):
    if room_id not in manager.rooms:
        raise HTTPException(status_code=404, detail="Room not found")
    
    room = manager.rooms[room_id]
    
    # Check if player is the room creator
    if player_id not in room.players or not room.players[player_id].is_creator:
        raise HTTPException(status_code=403, detail="Only room creator can start the game")
    
    if len(room.players) < room.min_players_to_start:
        raise HTTPException(status_code=400, detail=f"Need at least {room.min_players_to_start} players to start")
    
    room.started = True
    await manager.broadcast_to_room(room_id, {
        "type": "game_started",
        "message": "Game has started! Eliminate other players to win their money!",
        "settings": {
            "map_size": room.map_size,
            "game_duration": room.game_duration
        }
    })
    
    return {"message": "Game started successfully"}

@app.websocket("/api/ws/{player_id}")
async def websocket_endpoint(websocket: WebSocket, player_id: str):
    await manager.connect(websocket, player_id)
    
    # Find player in rooms
    player = None
    room = None
    for r in manager.rooms.values():
        if player_id in r.players:
            player = r.players[player_id]
            room = r
            break
    
    if not player or not room:
        await websocket.close(code=4000, reason="Player not found in any room")
        return
    
    # Send initial game state to the connected player
    await GameEngine.update_game_state(room)
    
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message["type"] == "move":
                # Update player position
                player.x = max(10, min(790, message["x"]))
                player.y = max(10, min(590, message["y"]))
            
            elif message["type"] == "shoot":
                if not player.is_alive:
                    continue
                
                # Check if bullet hits any player
                target_x = message["target_x"]
                target_y = message["target_y"]
                
                for target_player in room.players.values():
                    if (target_player.id != player.id and 
                        target_player.is_alive and
                        GameEngine.calculate_distance(target_player.x, target_player.y, target_x, target_y) < 25):
                        
                        killed = GameEngine.handle_bullet_hit(player, target_player)
                        
                        # Notify all players about the shot
                        await manager.broadcast_to_room(room.id, {
                            "type": "shot_fired",
                            "shooter": player.username,
                            "target": target_player.username,
                            "killed": killed,
                            "target_health": target_player.health
                        })
                        
                        if killed:
                            await manager.send_to_player(target_player.id, {
                                "type": "player_death",
                                "killer": player.username
                            })
                        break
            
            # Update game state
            await GameEngine.update_game_state(room)
            
    except WebSocketDisconnect:
        manager.disconnect(player_id)
        if room:
            manager.remove_player_from_room(room.id, player_id)
            await manager.broadcast_to_room(room.id, {
                "type": "player_left",
                "player": player.username
            })

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)