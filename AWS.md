# Run INS Grade Watch on Amazon EC2

This keeps the watcher online when your Mac is off. The setup uses **one Amazon Linux 2023 EC2 instance**, Docker, a persistent volume and a service that starts on reboot. You can disconnect SSH after the first report. No web server, inbound bot port or paid database is needed.

> [!IMPORTANT]
> On 30 December 2026, INS stopped answering from outside Uzbekistan, and AWS has no region there. Until that changes, this setup runs but cannot reach INS.

## Check the credit before launching

AWS offers eligible new customers a [$100 sign-up credit](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html). The [Free account plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) ends **six months after account creation or when credits run out**, whichever comes first. At that point access stops unless you upgrade. A paid account can incur charges beyond eligible credits. Check your actual balance, expiration date and account plan in AWS Billing. Budget alerts warn you about spending and do not impose a hard limit.

An example for US East (N. Virginia), Linux On-Demand, 730 hours per month, before credits and taxes

| Resource                                                 | Calculation    | Approximate monthly cost |
| -------------------------------------------------------- | -------------- | -----------------------: |
| [t3.micro](https://aws.amazon.com/ec2/instance-types/t3/) | 730 × $0.0104 |                    $7.59 |
| [Public IPv4](https://aws.amazon.com/vpc/pricing/)        | 730 × $0.005  |                    $3.65 |
| [12 GB gp3 disk](https://aws.amazon.com/ebs/pricing/)     | 12 × $0.08    |                    $0.96 |
| **Total**                                          |                |         **$12.20** |

Six months at those rates uses about **$73.20** of eligible credits. Actual prices depend on region and usage. Extra storage, snapshots, transfer, CPU surplus charges and other AWS resources can change the total. Check [AWS Pricing Calculator](https://calculator.aws/) and set a billing alert. Avoid a NAT gateway, load balancer and paid AMIs for this setup.

## 1. Prepare your Mac

If you have an older watcher, stop it with **Ctrl+C**. Use Python 3.10 or later. Run

```sh
git clone https://github.com/islamgeniy/ins-grade-watch.git ~/ins-grade-watch
cd ~/ins-grade-watch
sh start.sh env
```

The helper reuses your existing Telegram pairing or guides you through pairing a new [@BotFather](https://t.me/BotFather) bot. It prompts for INS credentials with input hidden. It creates a private `.env` with the four required values. Skip this command if you already filled in the file.

## 2. Launch one EC2 instance

In the [EC2 console](https://console.aws.amazon.com/ec2/), follow [Launch instance](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html). Check the review screen before launching.

- Select **Amazon Linux 2023**, x86-64, standard image with a **Free tier eligible** label, and **t3.micro**. Use On-Demand. Choose Standard CPU credits if available to avoid surplus CPU credit charges.
- Download an SSH key pair in PEM format. Keep it on your Mac. These steps assume you name the file `ins-watch.pem`.
- Use a public subnet with an automatically assigned public IPv4 address. In the security group, allow inbound SSH on TCP 22 from **My IP** only. Leave HTTP and HTTPS inbound disabled. The server needs outbound internet access.
- Use one encrypted **12 GB gp3** root disk with default IOPS and throughput. Check that the disk will be deleted on termination. No AWS API keys or instance role are required.
- Wait for the instance checks to pass. Copy the instance's public IPv4 address.

## 3. Copy the files and start the watcher

Run these commands **on the Mac**. Replace `YOUR_PUBLIC_IP` with the address you copied. Verify the server's SSH host key on the first connection.

```sh
cd ~/ins-grade-watch
KEY="$HOME/Downloads/ins-watch.pem"
HOST="ec2-user@YOUR_PUBLIC_IP"
chmod 400 "$KEY"
chmod 600 .env
scp -p -i "$KEY" .env "$HOST:~/ins-grade-watch.env"
ssh -i "$KEY" "$HOST"
```

Once logged in, run these commands **on EC2**.

```sh
sudo yum install -y git
git clone https://github.com/islamgeniy/ins-grade-watch.git
cd ins-grade-watch
sh deploy-ec2.sh
sudo journalctl -u ins-grade-watch-ec2 -f
```

The installer enables [Docker on Amazon Linux](https://docs.aws.amazon.com/AmazonECR/latest/userguide/getting-started-cli.html), builds the image and enables the watcher service. Only the project code and browser dependencies go into the image. The server uses `/home/ec2-user/ins-grade-watch.env` at runtime. The Docker volume `ins-grade-watch-data` keeps the session, grades and notification queue between restarts.

Wait for **INS checked** and check that the first Telegram report matches INS. Send **`/grades`** in your private chat. When the reply arrives, press **Ctrl+C** to exit the log viewer, then `exit` to close SSH. Your Mac can now be turned off. The first check on the server creates a fresh baseline and lists current grades.

## Operate and recover

Reconnect with SSH before using these commands. The public IP may change after stopping and starting an instance.

```sh
sudo systemctl status ins-grade-watch-ec2 --no-pager
sudo journalctl -u ins-grade-watch-ec2 -n 30 --no-pager
sudo systemctl restart ins-grade-watch-ec2
```

**To install new code from your Mac**, run `sh update-ec2.sh YOUR_PUBLIC_IP` in the project folder. It keeps your settings, session and history.

**If sign-in pauses**, tap **Try signing in again** in Telegram if your password is unchanged. Otherwise stop the service, correct your server settings in the private file, run setup once, and start the service only after setup succeeds. A simple restart preserves the pause so a bad password is not repeatedly submitted.

```sh
sudo systemctl stop ins-grade-watch-ec2
nano ~/ins-grade-watch.env
sudo docker run --rm --init --env-file "$HOME/ins-grade-watch.env" \
  --volume ins-grade-watch-data:/data ins-grade-watch:local setup
sudo systemctl start ins-grade-watch-ec2
```

If INS returns 503, check normal access from the instance. It may be unavailable from that network. Complete any required evaluations or interactive login challenges yourself. For a new semester, use the same stopped-service setup command with `setup --new-term`. Don't run the Mac watcher at the same time.

**When finished**, stop the bot with `sudo systemctl disable --now ins-grade-watch-ec2`. That stops monitoring only. To end ongoing AWS costs, keep any needed private data safely, then terminate the EC2 instance and verify in AWS that no unused disks, snapshots or reserved addresses remain. Termination can permanently erase the saved session and history. Check remaining credits and plan your next host before the Free plan expires.
