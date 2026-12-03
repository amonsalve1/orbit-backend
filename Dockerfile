FROM python:3.13-slim

RUN mkdir /usr/app
WORKDIR /usr/app

COPY requirements.txt .
RUN pip3 install -r requirements.txt

COPY . .

CMD ["gunicorn", "-w", "1", "--threads", "100", "-b", "0.0.0.0:8000", "app:app"]
