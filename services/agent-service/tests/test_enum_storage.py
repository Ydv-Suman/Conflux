import unittest

from sqlalchemy.dialects import postgresql

from app.assistants.models import Assistant
from app.budgets.models import BudgetReservation
from app.conversations.models import Conversation, Message
from app.runs.models import Run
from app.tasks.models import Task, TaskComment


class EnumStorageTests(unittest.TestCase):
    def test_enum_values_round_trip_with_migrated_postgres_types(self):
        dialect = postgresql.dialect()
        for model in (Assistant, BudgetReservation, Conversation, Message, Run, Task, TaskComment):
            for column in model.__table__.columns:
                enum_class = getattr(column.type, 'enum_class', None)
                if enum_class is None:
                    continue
                bind = column.type.bind_processor(dialect)
                result = column.type.result_processor(dialect, None)
                for member in enum_class:
                    with self.subTest(table=model.__tablename__, column=column.name, value=member.value):
                        self.assertEqual(bind(member), member.value)
                        self.assertEqual(result(member.value), member)
