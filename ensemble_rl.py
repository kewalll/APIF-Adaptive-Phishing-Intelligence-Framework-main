import numpy as np
import pandas as pd
import sqlite3
import json
import pickle
import os
from typing import Dict, List, Tuple, Optional
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

class QLearningAgent:

    def __init__(self, num_actions=3, learning_rate=0.1, discount_factor=0.9, 
                 exploration_rate=0.1, exploration_decay=0.995):
        self.num_actions = num_actions
        self.learning_rate = learning_rate
        self.discount_factor = discount_factor
        self.exploration_rate = exploration_rate
        self.exploration_decay = exploration_decay
        self.min_exploration_rate = 0.01

        self.q_tables = {
            'ml_weight': np.zeros(num_actions),
            'dl_weight': np.zeros(num_actions),
            'heuristic_weight': np.zeros(num_actions)
        }

        self.current_state = None

    def get_action(self, model_name: str) -> int:
        if np.random.random() < self.exploration_rate:
            return np.random.randint(0, self.num_actions)
        else:
            return np.argmax(self.q_tables[model_name])

    def update_q_table(self, model_name: str, action: int, reward: float, 
                      next_state_value: float = 0):
        current_q = self.q_tables[model_name][action]
        new_q = current_q + self.learning_rate * (reward + self.discount_factor * next_state_value - current_q)
        self.q_tables[model_name][action] = new_q

    def decay_exploration(self):
        self.exploration_rate = max(self.min_exploration_rate, 
                                  self.exploration_rate * self.exploration_decay)

    def get_weight_adjustment(self, model_name: str) -> float:
        action = self.get_action(model_name)

        if action == 0:
            return -0.05
        elif action == 1:
            return 0.0
        else:
            return 0.05

class EnsembleRL:

    def __init__(self, db_path: str = 'feedback.db'):
        self.db_path = db_path
        self.weights = {
            'ml': 0.4,
            'dl': 0.4,
            'heuristic': 0.2
        }
        self.rl_agent = QLearningAgent()
        self.feedback_history = []
        self.performance_history = []

        self._init_database()

        self._load_weights()

    def _init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email_id TEXT,
                prediction REAL,
                user_feedback INTEGER,
                ml_prob REAL,
                dl_prob REAL,
                heuristic_prob REAL,
                final_prob REAL,
                timestamp TEXT,
                weights_ml REAL,
                weights_dl REAL,
                weights_heuristic REAL
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                accuracy REAL,
                ml_weight REAL,
                dl_weight REAL,
                heuristic_weight REAL,
                total_feedback INTEGER
            )
        ''')

        conn.commit()
        conn.close()

    def _load_weights(self):
        if os.path.exists('ensemble_weights.pkl'):
            try:
                with open('ensemble_weights.pkl', 'rb') as f:
                    loaded_weights = pickle.load(f)
                    if isinstance(loaded_weights, dict) and 'ml' in loaded_weights:
                        self.weights = loaded_weights
                    else:
                        self.weights = {
                            'ml': 0.4,
                            'dl': 0.4,
                            'heuristic': 0.2
                        }
            except:
                self.weights = {
                    'ml': 0.4,
                    'dl': 0.4,
                    'heuristic': 0.2
                }

    def _save_weights(self):
        with open('ensemble_weights.pkl', 'wb') as f:
            pickle.dump(self.weights, f)

    def fuse_predictions(self, ml_prob: float, dl_prob: float, heuristic_prob: float) -> Tuple[float, Dict[str, float]]:
        final_prob = (self.weights['ml'] * ml_prob + 
                     self.weights['dl'] * dl_prob + 
                     self.weights['heuristic'] * heuristic_prob)
        
        contribution = {
            'ml': self.weights['ml'] * ml_prob,
            'dl': self.weights['dl'] * dl_prob,
            'heuristic': self.weights['heuristic'] * heuristic_prob
        }
        
        return final_prob, contribution

    def get_decision(self, probability: float, threshold: float = 0.5) -> Tuple[int, str]:
        prediction = 1 if probability >= threshold else 0
        
        if probability < 0.3:
            confidence = "High"
        elif probability < 0.7:
            confidence = "Medium"
        else:
            confidence = "High"
        
        return prediction, confidence

    def record_feedback(self, email_id: str, final_prob: float, user_feedback: int,
                       ml_prob: float, dl_prob: float, heuristic_prob: float):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        timestamp = datetime.now().isoformat()
        
        cursor.execute('''
            INSERT INTO feedback (email_id, prediction, user_feedback, ml_prob, dl_prob, 
                                heuristic_prob, final_prob, timestamp, weights_ml, 
                                weights_dl, weights_heuristic)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (email_id, final_prob, user_feedback, ml_prob, dl_prob, heuristic_prob,
              final_prob, timestamp, self.weights['ml'], self.weights['dl'], 
              self.weights['heuristic']))
        
        conn.commit()
        conn.close()
        
        reward = 1.0 if user_feedback == 1 else -1.0
        
        for model_name in ['ml_weight', 'dl_weight', 'heuristic_weight']:
            action = 1
            self.rl_agent.update_q_table(model_name, action, reward)
        
        self.rl_agent.decay_exploration()

    def get_performance_stats(self) -> Dict:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT AVG(user_feedback) FROM feedback WHERE timestamp >= datetime("now", "-7 days")')
        result = cursor.fetchone()
        accuracy = result[0] if result[0] is not None else 0.0
        
        cursor.execute('SELECT COUNT(*) FROM feedback')
        total_feedback = cursor.fetchone()[0]
        
        cursor.execute('SELECT timestamp, ml_weight, dl_weight, heuristic_weight FROM performance ORDER BY timestamp')
        weight_evolution = cursor.fetchall()
        
        conn.close()
        
        return {
            'overall_accuracy': accuracy,
            'total_feedback': total_feedback,
            'current_weights': self.weights,
            'weight_evolution': weight_evolution
        }
