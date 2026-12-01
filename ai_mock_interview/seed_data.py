"""Seed data for the Tech Practice Quiz (DuoGame port) and offline interview templates."""

COURSES_SEED = [
    {
        "title": "Software Engineering Fundamentals",
        "units": [
            {
                "title": "Unit 1: Core CS & Data Structures",
                "description": "Master algorithms, complexity, and common interview structures",
                "order": 1,
                "lessons": [
                    {
                        "title": "Time & Space Complexity",
                        "order": 1,
                        "challenges": [
                            {
                                "type": "SELECT",
                                "question": "What is the average-case lookup time complexity of a hash table?",
                                "order": 1,
                                "options": [
                                    {"text": "O(1)", "correct": True},
                                    {"text": "O(log n)", "correct": False},
                                    {"text": "O(n)", "correct": False},
                                    {"text": "O(n log n)", "correct": False},
                                ],
                            },
                            {
                                "type": "SELECT",
                                "question": "Which data structure uses LIFO (Last-In, First-Out) ordering?",
                                "order": 2,
                                "options": [
                                    {"text": "Queue", "correct": False},
                                    {"text": "Stack", "correct": True},
                                    {"text": "Min-Heap", "correct": False},
                                    {"text": "Trie", "correct": False},
                                ],
                            },
                            {
                                "type": "SELECT",
                                "question": "Which sorting algorithm guarantees O(n log n) worst-case time complexity?",
                                "order": 3,
                                "options": [
                                    {"text": "Quick Sort", "correct": False},
                                    {"text": "Insertion Sort", "correct": False},
                                    {"text": "Merge Sort", "correct": True},
                                    {"text": "Bubble Sort", "correct": False},
                                ],
                            },
                        ],
                    },
                    {
                        "title": "System Design & APIs",
                        "order": 2,
                        "challenges": [
                            {
                                "type": "SELECT",
                                "question": "Which HTTP status code indicates a newly created resource?",
                                "order": 1,
                                "options": [
                                    {"text": "200 OK", "correct": False},
                                    {"text": "201 Created", "correct": True},
                                    {"text": "204 No Content", "correct": False},
                                    {"text": "400 Bad Request", "correct": False},
                                ],
                            },
                            {
                                "type": "SELECT",
                                "question": "What is the primary purpose of a database index?",
                                "order": 2,
                                "options": [
                                    {"text": "Encrypt stored rows", "correct": False},
                                    {"text": "Speed up query lookups", "correct": True},
                                    {"text": "Compress backups", "correct": False},
                                    {"text": "Replace foreign keys", "correct": False},
                                ],
                            },
                        ],
                    },
                ],
            }
        ],
    },
    {
        "title": "Python & Backend Mastery",
        "units": [
            {
                "title": "Unit 1: Python Internals & Concurrency",
                "description": "Essential Python interview concepts and backend patterns",
                "order": 1,
                "lessons": [
                    {
                        "title": "Python Core Concepts",
                        "order": 1,
                        "challenges": [
                            {
                                "type": "SELECT",
                                "question": "What does the 'yield' keyword create inside a Python function?",
                                "order": 1,
                                "options": [
                                    {"text": "A coroutine lock", "correct": False},
                                    {"text": "A generator iterator", "correct": True},
                                    {"text": "A thread pool", "correct": False},
                                    {"text": "A static method", "correct": False},
                                ],
                            },
                            {
                                "type": "SELECT",
                                "question": "Which built-in Python type is immutable?",
                                "order": 2,
                                "options": [
                                    {"text": "list", "correct": False},
                                    {"text": "dict", "correct": False},
                                    {"text": "tuple", "correct": True},
                                    {"text": "set", "correct": False},
                                ],
                            },
                        ],
                    }
                ],
            }
        ],
    },
]
