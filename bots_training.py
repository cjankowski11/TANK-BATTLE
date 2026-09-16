from experience_replay import ReplayBuffer
from dqn import DQN
from game_bot_wrapper import Wrapper
from player import BotPlayer
from gameEngine import GameEngine
import torch
from gameView import GameView
import pygame
import sys
import matplotlib.pyplot as plt
import numpy as np
FRAME_JOINING = 8
FPS = 60
BATCH_SIZE = 64
MEMORY_SIZE = 200_000
WARMUP_STEPS = 50_000 // FRAME_JOINING
TOTAL_STEPS = 10_000_000 // FRAME_JOINING
TARGET_UPDATE_FREQ = 6000 // FRAME_JOINING
TANK_SAVE_FREQ = 1_000_000 // FRAME_JOINING
GAMMA = 0.999
LR = 1e-4
MAX_EPISODE_LENGTH = 5000 // FRAME_JOINING


not_learning_bot_nn = DQN(68, 18)
quality_nn = DQN(68, 18)
target_nn = DQN(68, 18)
target_nn.load_state_dict(quality_nn.state_dict())
target_nn.eval()
learning_bot = BotPlayer(f"bot{0}", neural_network=quality_nn, epsilon=0.6, epsilon_decay=0.999997, epsilon_min=0.12)
bots = [learning_bot]

for i in range(1, 4):
    bots.append(BotPlayer(f"bot{i}", neural_network=not_learning_bot_nn))
    if bots[i].name != learning_bot.name:
        # bots[i].load("models/v1_against_random/bot_v1_8.pth")
        pass

learning_bot.load("models/test/bot_25.pth")
target_nn.load_state_dict(quality_nn.state_dict())
quality_nn.train()
not_learning_bot_nn.eval()
target_nn.eval()
memory = ReplayBuffer(MEMORY_SIZE)
optimizer = torch.optim.Adam(quality_nn.parameters(), lr=LR)
criterion = torch.nn.SmoothL1Loss()
tick_duration = 1/FPS

game = GameEngine(bots, FPS)
wrapped_game = Wrapper(game, max_steps=MAX_EPISODE_LENGTH)
view = GameView()
walls = game.get_walls()
tanks = game.get_tanks()
view.update_walls(walls)
view.initialize_tanks_from_tank_engines(tanks)
current_state = None

rewards_plot = []

def reset_episode(game, view):
    global current_state
    wrapped_game.reset()
    # game.choose_map("maps/map2.txt")
    current_state = wrapped_game.get_obs(learning_bot)
    walls = game.get_walls()
    view.update_walls(walls)


def render(game, view):
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            pygame.quit()
            sys.exit()
    tanks = game.get_tanks()
    bullets = game.get_bullets()
    view.update_bullets_from_bullet_engine(bullets)
    for tank in tanks:
        view.update_tank(tank.player.name, tank.position.x, tank.position.y,
                         tank.angle, tank.bullets_left, tank.alive)
    view.draw_game()


reset_episode(game, view)
episode = 0

episode_reward = 0

for global_step in range(1, TOTAL_STEPS + 1):
    learning_alive_before = wrapped_game.is_player_alive(learning_bot)
    if learning_alive_before:
        state = current_state
        action = learning_bot.get_action(state)
    
    for bot in bots:
        if bot.name != learning_bot.name and wrapped_game.is_player_alive(bot):
            opp_state = wrapped_game.get_obs(bot)
            # bot.get_best_action(opp_state)

    for _ in range(FRAME_JOINING):

        for bot in bots:
            wrapped_game.update_bot(bot)

        game.update_bullets()
        # render(game, view)

    if learning_alive_before:
        is_alive_after = wrapped_game.is_player_alive(learning_bot)
        next_state = wrapped_game.get_obs(learning_bot)
        reward = wrapped_game.get_reward(learning_bot, current_state, next_state)
        episode_reward += reward
        
        done = (not is_alive_after) or game.is_finished()
        
        memory.push(state, action, reward, next_state, done)
        current_state = next_state

    wrapped_game.next_step()

    if len(memory) > WARMUP_STEPS:
        states, actions, rewards, next_states, dones = memory.sample(BATCH_SIZE)

        states_t = torch.tensor(states, dtype=torch.float32)
        actions_t = torch.tensor(actions, dtype=torch.int64).unsqueeze(1)
        rewards_t = torch.tensor(rewards, dtype=torch.float32).unsqueeze(1)
        next_states_t = torch.tensor(next_states, dtype=torch.float32)
        dones_t = torch.tensor(dones, dtype=torch.float32).unsqueeze(1)

        q_values = quality_nn(states_t)
        state_action_values = q_values.gather(1, actions_t)

        with torch.no_grad():
            next_q_values = target_nn(next_states_t).max(1)[0].unsqueeze(1)
            target_q_values = rewards_t + (GAMMA * next_q_values * (1.0 - dones_t))

        loss = criterion(state_action_values, target_q_values)

        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(quality_nn.parameters(), max_norm=1.0)
        optimizer.step()

    if global_step % TARGET_UPDATE_FREQ == 0:
        target_nn.load_state_dict(quality_nn.state_dict())
        
    if global_step % TANK_SAVE_FREQ == 0:
        learning_bot.save(f"models/test/bot_{(global_step // TANK_SAVE_FREQ+26)}.pth")

    learning_dead = not wrapped_game.is_player_alive(learning_bot)
    time_limit_reached = (wrapped_game.current_step >= MAX_EPISODE_LENGTH)
    if game.is_finished() or time_limit_reached or learning_dead:
        episode += 1
        print(f"Episode: {episode:4d} | Step: {global_step:6d} | Epsilon: {learning_bot.epsilon:.4f} | Reward: {episode_reward:.2f}")
        rewards_plot.append(episode_reward)
        episode_reward = 0.0
        reset_episode(game, view)


window = 50
smoothed = np.convolve(rewards_plot, np.ones(window) / window, mode='valid')

plt.plot(rewards_plot, alpha=0.3, label='Surowe nagrody')
plt.plot(range(window - 1, len(rewards_plot)), smoothed, label='Srednia (50)')
plt.xlabel('Epizod')
plt.ylabel('Nagroda')
plt.legend()
plt.show()




