"""Read side of adaptive_learning: never writes."""
from collections import Counter,defaultdict
from datetime import UTC
from app.modules.adaptive_learning.domain.model import *


class AdaptiveLearningQueries:
 def __init__(self,learning,repo,now):self.learning=learning;self.repo=repo;self.now=now
 def history(self,a,limit=30):return self.repo.history(a,limit)
