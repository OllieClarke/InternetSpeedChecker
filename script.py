from dotenv import load_dotenv
import os
import sys
import datetime
import json
import logging
import boto3
import requests
from botocore.exceptions import ClientError

logging.basicConfig(level=logging.INFO)

with open('speedoutput.txt', 'r') as file:
    content = file.read()

if not content.strip():
    logging.error("speedoutput.txt is empty - speedtest likely failed")
    sys.exit(1)

data = json.loads(content)

# Strip identifying info 
data.pop('interface', None)
data.pop('isp', None)

# Convert bandwidth from bytes/sec to Mbps for continuity with old data
data['download_mbps'] = round(data['download']['bandwidth'] * 8 / 1_000_000, 2)
data['upload_mbps'] = round(data['upload']['bandwidth'] * 8 / 1_000_000, 2)
data['ping_ms'] = data['ping']['latency']

output = json.dumps(data, indent=4)

timestamp = datetime.datetime.now().strftime('%Y%m%dT%H%M%S')
filename = f'speedoutput_{timestamp}.json'

load_dotenv()

# --- Configuration ---
CREDENTIAL_ENDPOINT = os.getenv("CREDENTIAL_ENDPOINT")
ROLE_ALIAS = os.getenv("ROLE_ALIAS")
THING_NAME = os.getenv("THING_NAME")
REGION = os.getenv("REGION")
CERT_PATH = os.getenv("CERT_PATH")
KEY_PATH = os.getenv("KEY_PATH")
ROOT_CA_PATH = os.getenv("ROOT_CA_PATH")
BUCKET_NAME = os.getenv("AWS_BUCKET_NAME")

# check that all env_vars are present
REQUIRED = ["CREDENTIAL_ENDPOINT", "ROLE_ALIAS", "THING_NAME", "REGION",
            "CERT_PATH", "KEY_PATH", "ROOT_CA_PATH", "AWS_BUCKET_NAME"]
missing = [k for k in REQUIRED if not os.getenv(k)]
if missing:
    logging.error("Missing env vars: %s", ", ".join(missing))
    sys.exit(1)

# function to get credentials using IOT certificate
# function to get credentials using IOT certificate
def get_iot_boto3_session() -> boto3.Session:
    """Exchanges the X.509 device certificate for temporary AWS STS credentials."""
    url = f"https://{CREDENTIAL_ENDPOINT}/role-aliases/{ROLE_ALIAS}/credentials"
    headers = {"x-amzn-iot-thingname": THING_NAME}

    response = requests.get(
        url,
        headers=headers,
        cert=(CERT_PATH, KEY_PATH),
        verify=ROOT_CA_PATH,
        timeout=10,
    )

    if not response.ok:
        logging.error("%s: %s", response.status_code, response.text)
    response.raise_for_status()

    creds = response.json()["credentials"]

    return boto3.Session(
        aws_access_key_id=creds["accessKeyId"],
        aws_secret_access_key=creds["secretAccessKey"],
        aws_session_token=creds["sessionToken"],
        region_name=REGION,
    )


#Use the certs and function to create a session
session = get_iot_boto3_session()
s3 = session.client("s3")

try:
    response = s3.put_object(Bucket=BUCKET_NAME, Key=filename, Body=output)
    logging.info(f"Uploaded {filename}")
except ClientError as e:
    logging.error(e)
    sys.exit(1)
