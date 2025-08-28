#!/usr/bin/env python3
"""
Enhanced Backend Test Suite for Battle Royale .IO Game
Tests all API endpoints, WebSocket functionality, and NEW enhanced features:
- Single Room Per User System
- Enhanced Room Creation with Settings
- Creator Controls
- Enhanced Game Start System
- Enhanced Room Listing
"""

import asyncio
import json
import requests
import websockets
import time
from typing import Dict, List
import uuid

# Use the production URL from frontend/.env
BASE_URL = "https://cryptobattle-1.preview.emergentagent.com/api"
WS_URL = "wss://cryptobattle-1.preview.emergentagent.com/api/ws"

class EnhancedBattleRoyaleAPITester:
    def __init__(self):
        self.session = requests.Session()
        self.created_rooms = []
        self.players = []
        self.test_users = ["GameMaster", "BattleKing", "WarriorPro", "CombatLord"]
        
    # ===== NEW ENHANCED FEATURES TESTS =====
    
    def test_single_room_per_user_system(self):
        """Test that users can only create one room at a time"""
        print("\n=== Testing Single Room Per User System ===")
        
        try:
            username = "SingleRoomTester"
            
            # Create first room
            response1 = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "First Room",
                    "mode": "free",
                    "creator_username": username,
                    "max_players": 10
                }
            )
            
            print(f"First room creation - Status: {response1.status_code}")
            print(f"First room response: {response1.json()}")
            
            if response1.status_code != 200:
                print("❌ Failed to create first room")
                return False
            
            first_room_id = response1.json()["room_id"]
            self.created_rooms.append(first_room_id)
            
            # Try to create second room with same username (should fail)
            response2 = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Second Room",
                    "mode": "free", 
                    "creator_username": username,
                    "max_players": 15
                }
            )
            
            print(f"Second room creation - Status: {response2.status_code}")
            print(f"Second room response: {response2.json()}")
            
            if response2.status_code == 400 and "already have an active room" in response2.json().get("detail", ""):
                print("✅ Single room per user system working correctly")
                return True
            else:
                print("❌ Should prevent creating multiple rooms per user")
                return False
                
        except Exception as e:
            print(f"❌ Error testing single room per user: {e}")
            return False
    
    def test_enhanced_room_creation_with_settings(self):
        """Test creating rooms with custom parameters"""
        print("\n=== Testing Enhanced Room Creation with Settings ===")
        
        try:
            username = "SettingsTester"
            
            # Test room with custom settings
            response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Custom Battle Arena",
                    "mode": "paid",
                    "creator_username": username,
                    "entry_fee": 25.0,
                    "max_players": 30,
                    "map_size": "large",
                    "game_duration": 600,
                    "min_players_to_start": 5
                }
            )
            
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.json()}")
            
            if response.status_code == 200:
                room_id = response.json()["room_id"]
                self.created_rooms.append(room_id)
                
                # Verify settings by checking room list
                rooms_response = self.session.get(f"{BASE_URL}/rooms")
                if rooms_response.status_code == 200:
                    rooms = rooms_response.json()["rooms"]
                    created_room = next((r for r in rooms if r["id"] == room_id), None)
                    
                    if created_room:
                        expected_settings = {
                            "max_players": 30,
                            "map_size": "large", 
                            "game_duration": 600,
                            "min_players_to_start": 5,
                            "entry_fee": 25.0,
                            "creator": username
                        }
                        
                        settings_match = all(
                            created_room.get(key) == value 
                            for key, value in expected_settings.items()
                        )
                        
                        if settings_match:
                            print("✅ Enhanced room creation with custom settings working")
                            return True
                        else:
                            print(f"❌ Settings mismatch. Expected: {expected_settings}")
                            print(f"Got: {created_room}")
                            return False
                    else:
                        print("❌ Created room not found in room list")
                        return False
                else:
                    print("❌ Failed to fetch room list for verification")
                    return False
            else:
                print("❌ Failed to create room with custom settings")
                return False
                
        except Exception as e:
            print(f"❌ Error testing enhanced room creation: {e}")
            return False
    
    def test_parameter_validation(self):
        """Test parameter validation for room creation"""
        print("\n=== Testing Parameter Validation ===")
        
        try:
            username = "ValidationTester"
            
            # Test with extreme values to check validation
            response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Validation Test Room",
                    "mode": "free",
                    "creator_username": username,
                    "max_players": 100,  # Should be capped at 50
                    "game_duration": 3600,  # Should be capped at 1800
                    "min_players_to_start": 1
                }
            )
            
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.json()}")
            
            if response.status_code == 200:
                room_id = response.json()["room_id"]
                self.created_rooms.append(room_id)
                print("✅ Parameter validation test room created")
                return True
            else:
                print("❌ Failed to create validation test room")
                return False
                
        except Exception as e:
            print(f"❌ Error testing parameter validation: {e}")
            return False
    
    def test_creator_controls_update_settings(self):
        """Test room settings update endpoint for creator controls"""
        print("\n=== Testing Creator Controls - Update Settings ===")
        
        try:
            username = "CreatorTester"
            
            # Create room first
            create_response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Creator Control Room",
                    "mode": "free",
                    "creator_username": username,
                    "max_players": 10
                }
            )
            
            if create_response.status_code != 200:
                print("❌ Failed to create room for creator test")
                return False
            
            room_id = create_response.json()["room_id"]
            self.created_rooms.append(room_id)
            
            # Join room as creator
            join_response = self.session.post(
                f"{BASE_URL}/join-room",
                params={
                    "room_id": room_id,
                    "username": username
                }
            )
            
            if join_response.status_code != 200:
                print("❌ Failed to join room as creator")
                return False
            
            creator_player_id = join_response.json()["player_id"]
            self.players.append({
                "id": creator_player_id,
                "username": username,
                "room_id": room_id,
                "is_creator": True
            })
            
            # Test updating room settings as creator
            update_response = self.session.post(
                f"{BASE_URL}/update-room-settings",
                params={
                    "room_id": room_id,
                    "player_id": creator_player_id,
                    "max_players": 25,
                    "map_size": "large",
                    "game_duration": 450,
                    "min_players_to_start": 3
                }
            )
            
            print(f"Update settings - Status: {update_response.status_code}")
            print(f"Update response: {update_response.json()}")
            
            if update_response.status_code == 200:
                print("✅ Creator can update room settings")
                return True
            else:
                print("❌ Creator failed to update room settings")
                return False
                
        except Exception as e:
            print(f"❌ Error testing creator controls: {e}")
            return False
    
    def test_non_creator_cannot_update_settings(self):
        """Test that non-creators cannot update room settings"""
        print("\n=== Testing Non-Creator Cannot Update Settings ===")
        
        try:
            creator_username = "RoomCreator"
            non_creator_username = "RegularPlayer"
            
            # Create room
            create_response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Permission Test Room",
                    "mode": "free",
                    "creator_username": creator_username
                }
            )
            
            if create_response.status_code != 200:
                print("❌ Failed to create room")
                return False
            
            room_id = create_response.json()["room_id"]
            self.created_rooms.append(room_id)
            
            # Join as non-creator
            join_response = self.session.post(
                f"{BASE_URL}/join-room",
                params={
                    "room_id": room_id,
                    "username": non_creator_username
                }
            )
            
            if join_response.status_code != 200:
                print("❌ Failed to join room as non-creator")
                return False
            
            non_creator_player_id = join_response.json()["player_id"]
            
            # Try to update settings as non-creator (should fail)
            update_response = self.session.post(
                f"{BASE_URL}/update-room-settings",
                params={
                    "room_id": room_id,
                    "player_id": non_creator_player_id,
                    "max_players": 15
                }
            )
            
            print(f"Non-creator update - Status: {update_response.status_code}")
            print(f"Non-creator response: {update_response.json()}")
            
            if update_response.status_code == 403:
                print("✅ Non-creator correctly prevented from updating settings")
                return True
            else:
                print("❌ Non-creator should be prevented from updating settings")
                return False
                
        except Exception as e:
            print(f"❌ Error testing non-creator permissions: {e}")
            return False
    
    def test_enhanced_game_start_system(self):
        """Test that only room creator can start game with player_id parameter"""
        print("\n=== Testing Enhanced Game Start System ===")
        
        try:
            creator_username = "GameStarter"
            
            # Create room
            create_response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Game Start Test Room",
                    "mode": "free",
                    "creator_username": creator_username,
                    "min_players_to_start": 2
                }
            )
            
            if create_response.status_code != 200:
                print("❌ Failed to create room")
                return False
            
            room_id = create_response.json()["room_id"]
            self.created_rooms.append(room_id)
            
            # Join as creator
            creator_join = self.session.post(
                f"{BASE_URL}/join-room",
                params={
                    "room_id": room_id,
                    "username": creator_username
                }
            )
            
            if creator_join.status_code != 200:
                print("❌ Failed to join as creator")
                return False
            
            creator_player_id = creator_join.json()["player_id"]
            
            # Join second player
            player2_join = self.session.post(
                f"{BASE_URL}/join-room",
                params={
                    "room_id": room_id,
                    "username": "SecondPlayer"
                }
            )
            
            if player2_join.status_code != 200:
                print("❌ Failed to join second player")
                return False
            
            player2_id = player2_join.json()["player_id"]
            
            # Test non-creator trying to start game (should fail)
            non_creator_start = self.session.post(
                f"{BASE_URL}/start-game/{room_id}",
                params={"player_id": player2_id}
            )
            
            print(f"Non-creator start - Status: {non_creator_start.status_code}")
            
            if non_creator_start.status_code != 403:
                print("❌ Non-creator should be prevented from starting game")
                return False
            
            # Test creator starting game (should succeed)
            creator_start = self.session.post(
                f"{BASE_URL}/start-game/{room_id}",
                params={"player_id": creator_player_id}
            )
            
            print(f"Creator start - Status: {creator_start.status_code}")
            print(f"Creator start response: {creator_start.json()}")
            
            if creator_start.status_code == 200:
                print("✅ Enhanced game start system working correctly")
                return True
            else:
                print("❌ Creator failed to start game")
                return False
                
        except Exception as e:
            print(f"❌ Error testing enhanced game start: {e}")
            return False
    
    def test_enhanced_room_listing(self):
        """Test that room listing includes new enhanced fields"""
        print("\n=== Testing Enhanced Room Listing ===")
        
        try:
            username = "ListingTester"
            
            # Create room with custom settings
            create_response = self.session.post(
                f"{BASE_URL}/rooms",
                params={
                    "name": "Enhanced Listing Room",
                    "mode": "paid",
                    "creator_username": username,
                    "entry_fee": 15.0,
                    "max_players": 25,
                    "map_size": "large",
                    "game_duration": 480,
                    "min_players_to_start": 4
                }
            )
            
            if create_response.status_code != 200:
                print("❌ Failed to create room for listing test")
                return False
            
            room_id = create_response.json()["room_id"]
            self.created_rooms.append(room_id)
            
            # Get room listing
            list_response = self.session.get(f"{BASE_URL}/rooms")
            
            print(f"Room listing - Status: {list_response.status_code}")
            
            if list_response.status_code != 200:
                print("❌ Failed to get room listing")
                return False
            
            rooms = list_response.json()["rooms"]
            test_room = next((r for r in rooms if r["id"] == room_id), None)
            
            if not test_room:
                print("❌ Created room not found in listing")
                return False
            
            # Check for enhanced fields
            required_fields = [
                "id", "name", "mode", "entry_fee", "players", "max_players",
                "map_size", "game_duration", "min_players_to_start", 
                "creator", "started"
            ]
            
            missing_fields = [field for field in required_fields if field not in test_room]
            
            if missing_fields:
                print(f"❌ Missing enhanced fields in room listing: {missing_fields}")
                return False
            
            print(f"✅ Enhanced room listing includes all required fields")
            print(f"Room data: {test_room}")
            return True
                
        except Exception as e:
            print(f"❌ Error testing enhanced room listing: {e}")
            return False

class WebSocketTester:
    def __init__(self):
        self.connections = {}
    
    async def test_websocket_room_settings_broadcast(self, creator_player_id: str, room_id: str):
        """Test WebSocket room_settings_updated messages"""
        print("\n=== Testing WebSocket Room Settings Broadcast ===")
        
        try:
            # Connect WebSocket for creator
            uri = f"{WS_URL}/{creator_player_id}"
            websocket = await websockets.connect(uri)
            self.connections[creator_player_id] = websocket
            
            print("✅ WebSocket connected for settings test")
            
            # Listen for initial messages and then test settings update
            try:
                # Wait for initial game state
                initial_msg = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                print(f"Received initial message: {json.loads(initial_msg).get('type', 'unknown')}")
                
                # Now test settings update via API (this should trigger WebSocket broadcast)
                api_tester = EnhancedBattleRoyaleAPITester()
                update_response = api_tester.session.post(
                    f"{BASE_URL}/update-room-settings",
                    params={
                        "room_id": room_id,
                        "player_id": creator_player_id,
                        "max_players": 35,
                        "map_size": "large"
                    }
                )
                
                if update_response.status_code == 200:
                    # Listen for room_settings_updated message
                    settings_msg = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                    settings_data = json.loads(settings_msg)
                    
                    if settings_data.get("type") == "room_settings_updated":
                        print("✅ Room settings WebSocket broadcast working")
                        print(f"Settings update: {settings_data}")
                        return True
                    else:
                        print(f"❌ Expected room_settings_updated, got: {settings_data.get('type')}")
                        return False
                else:
                    print("❌ Settings update API call failed")
                    return False
                    
            except asyncio.TimeoutError:
                print("❌ Timeout waiting for WebSocket messages")
                return False
                
        except Exception as e:
            print(f"❌ Error testing WebSocket settings broadcast: {e}")
            return False
        finally:
            if creator_player_id in self.connections:
                await self.connections[creator_player_id].close()
                del self.connections[creator_player_id]
    
    async def close_connections(self):
        """Close all WebSocket connections"""
        for player_id, websocket in self.connections.items():
            try:
                await websocket.close()
            except:
                pass
        self.connections.clear()

async def run_enhanced_tests():
    """Run all enhanced backend tests"""
    print("🎮 Starting Enhanced Battle Royale .IO Backend Tests")
    print("=" * 60)
    
    api_tester = EnhancedBattleRoyaleAPITester()
    ws_tester = WebSocketTester()
    
    results = {
        "enhanced_tests": [],
        "websocket_tests": []
    }
    
    # Enhanced Feature Tests
    print("\n🚀 ENHANCED FEATURES TESTS")
    print("-" * 40)
    
    # Test single room per user system
    results["enhanced_tests"].append(("Single Room Per User System", 
                                    api_tester.test_single_room_per_user_system()))
    
    # Test enhanced room creation with settings
    results["enhanced_tests"].append(("Enhanced Room Creation with Settings", 
                                    api_tester.test_enhanced_room_creation_with_settings()))
    
    # Test parameter validation
    results["enhanced_tests"].append(("Parameter Validation", 
                                    api_tester.test_parameter_validation()))
    
    # Test creator controls
    results["enhanced_tests"].append(("Creator Controls - Update Settings", 
                                    api_tester.test_creator_controls_update_settings()))
    
    # Test non-creator permissions
    results["enhanced_tests"].append(("Non-Creator Permission Denial", 
                                    api_tester.test_non_creator_cannot_update_settings()))
    
    # Test enhanced game start system
    results["enhanced_tests"].append(("Enhanced Game Start System", 
                                    api_tester.test_enhanced_game_start_system()))
    
    # Test enhanced room listing
    results["enhanced_tests"].append(("Enhanced Room Listing", 
                                    api_tester.test_enhanced_room_listing()))
    
    # WebSocket Enhanced Tests
    print("\n🌐 ENHANCED WEBSOCKET TESTS")
    print("-" * 40)
    
    # Test WebSocket room settings broadcast if we have a creator
    creator_found = False
    for player in api_tester.players:
        if player.get("is_creator"):
            ws_result = await ws_tester.test_websocket_room_settings_broadcast(
                player["id"], player["room_id"]
            )
            results["websocket_tests"].append(("Room Settings WebSocket Broadcast", ws_result))
            creator_found = True
            break
    
    if not creator_found:
        print("⚠️ No creator player found for WebSocket settings test")
        results["websocket_tests"].append(("Room Settings WebSocket Broadcast", False))
    
    # Clean up WebSocket connections
    await ws_tester.close_connections()
    
    # Print Results Summary
    print("\n📊 ENHANCED TEST RESULTS SUMMARY")
    print("=" * 60)
    
    print("\n🚀 Enhanced Feature Tests:")
    enhanced_passed = 0
    for test_name, result in results["enhanced_tests"]:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {test_name}: {status}")
        if result:
            enhanced_passed += 1
    
    print(f"\nEnhanced Tests: {enhanced_passed}/{len(results['enhanced_tests'])} passed")
    
    print("\n🌐 Enhanced WebSocket Tests:")
    ws_passed = 0
    for test_name, result in results["websocket_tests"]:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {test_name}: {status}")
        if result:
            ws_passed += 1
    
    print(f"\nWebSocket Tests: {ws_passed}/{len(results['websocket_tests'])} passed")
    
    total_tests = len(results["enhanced_tests"]) + len(results["websocket_tests"])
    total_passed = enhanced_passed + ws_passed
    
    print(f"\n🎯 OVERALL ENHANCED FEATURES: {total_passed}/{total_tests} tests passed ({total_passed/total_tests*100:.1f}%)")
    
    return results

if __name__ == "__main__":
    asyncio.run(run_enhanced_tests())