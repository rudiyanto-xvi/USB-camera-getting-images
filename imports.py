import base64
import socket
import subprocess
import sys
import os
import json
import cv2
import logging
import math
import re
import string
import time

from logging.handlers import RotatingFileHandler
from datetime import datetime
from threading import Thread

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from license import LicenseExpiredError, LicenseValidator