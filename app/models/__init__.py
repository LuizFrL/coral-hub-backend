# Import all models so Alembic can detect them
from app.models.user import User, Academy  # noqa: F401
from app.models.video import Video, VideoInteraction  # noqa: F401
from app.models.training import TrainingSession, Roll  # noqa: F401
from app.models.social import Friendship  # noqa: F401
from app.models.gameplan import GamePlan, GamePlanNode, GamePlanEdge  # noqa: F401
from app.models.subscription import Subscription  # noqa: F401
from app.models.news import NewsItem  # noqa: F401
from app.models.ai import AIConversation, AIMessage  # noqa: F401
from app.models.playlist import Playlist, PlaylistItem  # noqa: F401
