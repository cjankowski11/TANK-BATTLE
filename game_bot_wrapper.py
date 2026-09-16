from gameEngine import GameEngine
import numpy as np
import math
NUM_OF_CLOSEST_WALLS = 5
NUM_OF_CLOSEST_BULLETS = 5


class Wrapper():
    def __init__(self, game_engine: GameEngine, max_steps=3000):
        self.game = game_engine
        self.rewarded_kills = []
        self.max_steps = max_steps
        self.current_step = 0

    def get_tank(self, player):
        return self.game.get_tank(player)

    def sorted_walls(self, player):
        tank = self.get_tank(player)
        walls = self.game.get_walls()
        sorted_walls = sorted(
            walls,
            key=lambda w: self.calculate_distance_from_wall(tank, w)
        )
        return sorted_walls
    
    def enemy_sorted_bullets(self, player):
        tank = self.get_tank(player)
        bullets = self.game.get_bullets()
        enemy_bullets = [bullet for bullet in bullets if bullet.player.name != player.name]
        sorted_bullets = sorted(
            enemy_bullets,
            key=lambda b: self.calculate_distance_from_bullet(tank, b)
        )
        return sorted_bullets

    def get_player_bullets(self, player):
        bullets = self.game.get_bullets()
        player_bullets = [bullet for bullet in bullets if bullet.player.name == player.name]
        return player_bullets
    
    def calculate_distance_from_bullet(self, tank, bullet):
        tank_position, bullet_position = tank.get_position(), bullet.get_position()
        return ((tank_position.x - bullet_position.x)**2 +
                (tank_position.y - bullet_position.y)**2)**0.5

    def calculate_distance_from_wall(self, tank, wall):
        tank_pos = tank.get_position()
        closest_x = max(wall.left, min(tank_pos.x, wall.right))
        closest_y = max(wall.top, min(tank_pos.y, wall.bottom))

        dx = tank_pos.x - closest_x
        dy = tank_pos.y - closest_y
        return (dx**2 + dy**2) ** 0.5

    def calculate_distance_from_enemy(self, tank, enemy):
        tank_position = tank.get_position()
        enemy_position = enemy.get_position()
        return ((tank_position.x - enemy_position.x)**2 +
                (tank_position.y - enemy_position.y)**2)**0.5

    def get_tank_position(self, player):
        tank = self.get_tank(player)
        return tank.get_position()

    def get_tank_angle(self, player):
        tank = self.get_tank(player)
        return tank.angle

    def get_enemies(self, player):
        player_name = player.name
        all_tanks = self.game.get_tanks()
        return [tank for tank in all_tanks if tank.player.name != player_name]

    def sorted_enemies(self, player):
        player_tank = self.get_tank(player)
        enemies = self.get_enemies(player)
    
        alive_enemies = [e for e in enemies if e.is_alive()]
        return sorted(
            alive_enemies,
            key=lambda e: self.calculate_distance_from_enemy(player_tank, e))

    def get_raycast_vision(self, player):
        tank = self.get_tank(player)
        point_x, point_y = tank.position
        point_angle = tank.angle + 180
        points = []
        for _ in range(8):
            points.append(self.calculate_raycast_point(point_x, point_y, point_angle))
            point_angle += 45
        distances = [((point[0]-point_x)**2 + (point[1]-point_y)**2)**0.5
                     for point in points]
        return distances
    
    def calculate_raycast_point(self, x, y, angle, step=10):
        walls = self.game.get_walls()
        rad = math.radians(angle)
        dx = math.sin(rad) * step
        dy = math.cos(rad) * step
        width = self.game.width
        height = self.game.height
        while 0 < x < width and 0 < y < height:
            if self.check_point_walls_collision(x, y, walls):
                return x, y
            x += dx
            y += dy
        return min(max(x, 0), width), min(max(y, 0), height)

    def check_point_walls_collision(self, x, y, walls):
        return any(wall.collidepoint(x, y) for wall in walls)

    def get_obs(self, player):
        width = self.game.width
        height = self.game.height
        tank_max_amo = self.game.tank_max_amunition
        tank = self.get_tank(player)
        if not tank.is_alive():
            return np.zeros(68, dtype=np.float32)
        position = tank.position
        angle = tank.angle / 360
        bullets_left = tank.bullets_left / tank_max_amo
        is_able_to_shoot = 1.0 if tank.is_able_to_shoot() else 0.0
        player_bullets = self.get_player_bullets(player)
        player_bullets_positions = [((bullet.position.x-position.x)/width,
                                    (bullet.position.y-position.y)/height,
                                    bullet.angle/360)
                                    for bullet in player_bullets]
        if len(player_bullets_positions) < 10:
            for _ in range(10 - len(player_bullets_positions)):
                player_bullets_positions.append((-1.0, -1.0, 0.0))
        sorted_enemies = self.sorted_enemies(player)
        enemy_positions = [((enemy.position.x-position.x)/width,
                           (enemy.position.y-position.y)/height,
                           enemy.angle/360, 1.0 if enemy.alive else 0.0)
                           for enemy in sorted_enemies]
        
        if len(enemy_positions) < 3:
            for _ in range(3 - len(enemy_positions)):
                enemy_positions.append((-1.0, -1.0, 0.0, 0.0))

        enemy_sorted_bullets = self.enemy_sorted_bullets(player)
        enemy_bullets_positions = [((bullet.position.x-position.x)/width,
                                    (bullet.position.y-position.y)/height,
                                    bullet.angle/360)
                                   for bullet in enemy_sorted_bullets]
        
        if len(enemy_bullets_positions) < 5:
            for _ in range(5 - len(enemy_bullets_positions)):
                enemy_bullets_positions.append((-1.0, -1.0, 0.0))

        raycast_vision = self.get_raycast_vision(player)
        max_ray_distance = (width**2 + height**2) ** 0.5
        raycast_vision = [raycast / max_ray_distance for raycast in raycast_vision]
        return np.array([angle, bullets_left, is_able_to_shoot] +
                        [i for bullet in player_bullets_positions[:10] for i in bullet] +
                        [i for enemy in enemy_positions[:3] for i in enemy] +
                        [i for bullet in enemy_bullets_positions[:5] for i in bullet] +
                        raycast_vision, dtype=np.float32)
        
    def does_player_kill_someone(self, player):
        kills = self.game.get_kills(player)
        for kill in kills:
            if kill not in self.rewarded_kills:
                self.rewarded_kills.append(kill)
                return True
        return False

    def get_aim_reward(self, tank, enemy_tank):
        dx = enemy_tank.position.x - tank.position.x
        dy = enemy_tank.position.y - tank.position.y
        dist = (dx**2 + dy**2)**0.5
        if dist == 0:
            return 1.0
        
        dir_to_enemy_x = dx / dist
        dir_to_enemy_y = dy / dist

        rad = math.radians(tank.angle+180)
        tank_dir_x = math.sin(rad)
        tank_dir_y = math.cos(rad)

        dot_product = dir_to_enemy_x * tank_dir_x + dir_to_enemy_y * tank_dir_y
        
        aim_alignment = (dot_product + 1.0) / 2.0
        return aim_alignment

    def get_reward(self, player, prev_state, current_obs):
        reward = -0.004
        if self.does_player_kill_someone(player):
            reward += 10.0
        if not self.is_player_alive(player):
            reward -= 5.0
            return reward
        
        # if player.get_instructions()["shoot"]:
        #     reward -= 0.2
        enemies = self.sorted_enemies(player)
        if enemies:
            tank = self.get_tank(player)
            if prev_state is not None and prev_state[36] > 0.5 and current_obs[36] > 0.5:
                prev_dx = prev_state[33] * self.game.width
                prev_dy = prev_state[34] * self.game.height
                prev_dist = (prev_dx**2 + prev_dy**2)**0.5

                curr_dx = current_obs[33] * self.game.width
                curr_dy = current_obs[34] * self.game.height
                curr_dist = (curr_dx**2 + curr_dy**2)**0.5

                delta = prev_dist - curr_dist
                delta = max(-15.0, min(15.0, delta))
                reward += delta * 0.001
                
            enemy_distance = self.calculate_distance_from_enemy(tank, enemies[0])
            reward_distance = 250
            max_ray_distance = (self.game.width**2 + self.game.height**2)**0.5
            wall_distance = current_obs[60] * max_ray_distance
            shoot = player.get_instructions()["shoot"]
            if wall_distance > enemy_distance < reward_distance and delta >= 0 and shoot:
                aim_score = self.get_aim_reward(tank, enemies[0])
                reward += (aim_score - 0.5) * 0.01
            else:
                reward -= 0.01
        return reward
    
    def is_game_finished(self):
        return self.game.is_finished()

    def is_player_alive(self, player):
        tank = self.get_tank(player)
        return tank.alive

    def update_bot(self, bot):
        instructions = bot.get_instructions()
        self.game.update_tank(
                    bot, instructions["w"], instructions["a"],
                    instructions["s"], instructions["d"], instructions["shoot"])

    def next_step(self):
        self.current_step += 1

    def reset(self):
        self.game.reset()
        self.current_step = 0
        self.rewarded_kills = []