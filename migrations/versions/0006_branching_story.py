from alembic import op
import sqlalchemy as sa

revision = '0006_branching_story'
down_revision = '0005_classroom_seats'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('story_runs',
        sa.Column('sid', sa.String(32), sa.ForeignKey('trainings.id'), primary_key=True),
        sa.Column('version', sa.String(48), nullable=False), sa.Column('title', sa.String(100), nullable=False),
        sa.Column('rubric', sa.String(40), nullable=False), sa.Column('revision', sa.Integer, nullable=False),
        sa.Column('screen', sa.JSON, nullable=False), sa.Column('state', sa.JSON, nullable=False),
        sa.Column('score_status', sa.String(12), nullable=False), sa.Column('score_error', sa.Text))
    op.create_table('story_steps',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('sid', sa.String(32), sa.ForeignKey('story_runs.sid'), nullable=False),
        sa.Column('seq', sa.Integer, nullable=False), sa.Column('request_id', sa.String(36), nullable=False),
        sa.Column('screen', sa.JSON, nullable=False), sa.Column('picked', sa.JSON, nullable=False),
        sa.Column('before', sa.JSON, nullable=False), sa.Column('after', sa.JSON, nullable=False),
        sa.Column('created', sa.String, nullable=False),
        sa.UniqueConstraint('sid', 'seq'), sa.UniqueConstraint('sid', 'request_id'))


def downgrade():
    op.drop_table('story_steps')
    op.drop_table('story_runs')
