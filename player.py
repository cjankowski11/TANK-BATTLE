import random
import pygame
from dqn import DQN
import torch
import random

ACTION_MAP = [
    (False, False, False, False, False),
    (True,  False, False, False, False),
    (False, True,  False, False, False),
    (False, False, True,  False, False),
    (False, False, False, True,  False),
    (True,  True,  False, False, False),
    (True,  False, False, True,  False),
    (False, True,  True,  False, False),
    (False, False, True,  True,  False),
    
    (False, False, False, False, True),
    (True,  False, False, False, True),
    (False, True,  False, False, True),
    (False, False, True,  False, True),
    (False, False, False, True,  True),
    (True,  True,  False, False, True),
    (True,  False, False, True,  True),
    (False, True,  True,  False, True),
    (False, False, True,  True,  True),
]


class Player:
    def __init__(self, name="player", ready_status=None, lta=None):
        self.name = name
        self.points = 0
        self.ready = ready_status
        self.last_time_active = lta
        self.active_instructions = {
            "w": False, "a": False, "s": False,
            "d": False, "shoot": False}
        
    def update(self, w, a, s, d, shoot):
        self.active_instructions = {
            "w": w, "a": a, "s": s, "d": d, "shoot": shoot}
        
    def get_instructions(self):
        return self.active_instructions
    
    def is_bot(self):
        return False
    
    def add_point(self):
        self.points += 1

    def set_ready_status(self, ready_status):
        self.ready = ready_status

    def set_last_active_time(self, lta):
        self.last_time_active = lta

    def set_name(self, name):
        self.name = name

    def __repr__(self):
        return self.name


class BotPlayer(Player):
    def __init__(self, name="bot", neural_network=None, epsilon=1,
                 epsilon_min=0.005, epsilon_decay=0.99999):
        super().__init__(name)
        self.walls = []
        self.bullets = []
        self.players = {}
        self.nn = neural_network
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay

    def _prepare_state_tensor(self, state):
        if not isinstance(state, torch.Tensor):
            state = torch.tensor(state, dtype=torch.float32)
        if state.dim() == 1:
            state = state.unsqueeze(0)
        return state

    def get_action(self, state):
        if random.random() < self.epsilon:
            action = random.randint(0, 17)
        else:
            with torch.no_grad():
                state_t = self._prepare_state_tensor(state)
                q_values = self.nn(state_t)
                action = torch.argmax(q_values, dim=1).item()

        self.update_epsilon()
        self.update_instructions(action)
        return action

    @torch.no_grad()
    def get_best_action(self, state):
        state_t = self._prepare_state_tensor(state)
        q_values = self.nn(state_t)
        action = torch.argmax(q_values, dim=1).item()
        self.update_instructions(action)
        return action
    
    def is_bot(self):
        return True

    def update_epsilon(self):
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def update_instructions(self, action):
        w, a, s, d, shoot = ACTION_MAP[action]
        self.update(w, a, s, d, shoot)

    def save(self, filepath):
        if self.nn is not None:
            torch.save(self.nn.state_dict(), filepath)

    def load(self, filepath):
        if self.nn is not None:
            self.nn.load_state_dict(torch.load(filepath, weights_only=True))


        

