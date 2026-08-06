"""Jinja2 环境 (独立模块，避免循环导入)"""
import os
from jinja2 import Environment, FileSystemLoader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
jinja_env = Environment(
    loader=FileSystemLoader(os.path.join(ROOT, "templates")),
    autoescape=True,
)
