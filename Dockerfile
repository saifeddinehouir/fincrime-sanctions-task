FROM python:3.12-slim
WORKDIR /task
COPY . /task
RUN pip install --no-cache-dir -r requirements.txt
# The agent edits app/screen.py; solution/ and baselines/ are removed from the agent's sandbox.
CMD ["pytest", "-q"]
