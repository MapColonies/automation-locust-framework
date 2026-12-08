
FROM locustio/locust:2.36.2

RUN pip3 install --no-cache-dir locust_plugins==4.7.0

WORKDIR /mnt/locust

COPY . /mnt/locust/

RUN pip3 install --no-cache-dir -r requirements.txt