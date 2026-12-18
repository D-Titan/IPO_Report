#Update Report without info cards
import requests
import json
import pandas as pd
from bs4 import BeautifulSoup as bs
from datetime import datetime, timedelta

import os

import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from io import StringIO
from jinja2 import Template

# Setup mailing details

sender = json.loads(os.environ.get('SENDER'))
urls = json.loads(os.environ.get('URLS'))
db = json.loads(os.environ.get('db'))

url = urls['domain']
reportApi = urls['reportApi']
updateurl = urls['updateurl']
dbUrl = db['dbUrl']
dbApikey = db['dbApikey']

dbheaders={
	"apikey":dbApikey,
	"Authorization": f"Bearer {dbApikey}",
	"Content-Type":"application/json"
}

dbquery_params = {
        "select": "id,email",  # The "SELECT" part
        "processed": "eq.FALSE"    # The "WHERE" part
}

response = requests.get(dbUrl, headers = dbheaders, params=dbquery_params)
receivers = pd.DataFrame(response.json())

SENDER_EMAIL = sender['email']
SENDER_PASSWORD =sender['pass']
RECEIVER_EMAIL = receivers['email'] if not receivers.empty else pd.Series()
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465

def fetch(link : str, headers : dict = { "User-Agent": "Mozilla/5.0", "Accept": "application/json" }, params : dict = {}) :
    return requests.get(link, headers = headers).content

def send_email(template,title):

    # Create a secure SSL context
    context = ssl.create_default_context()

    try:
        # Using a 'with' statement ensures the connection is automatically closed
        print(f"Connecting to {SMTP_SERVER} on port {SMTP_PORT}...")

        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=context) as server:

            print("Logging in...")
            server.login(SENDER_EMAIL, SENDER_PASSWORD)

            print("Sending email...")

            i = 0
            for email in RECEIVER_EMAIL:

              # Create the Email Message
              message = MIMEMultipart("alternative")
              message["Subject"] = title
              message["From"] = f'IPO REPORT <{SENDER_EMAIL}>'
              message["To"] = email

              # Attach the HTML body to the message
              part = MIMEText(template.format(email=email), "html")
              message.attach(part)

              server.sendmail(SENDER_EMAIL, email, message.as_string())
              i+=1

            print(f"{i} email{'s' if i>0 else ''} sent successfully!")

    except smtplib.SMTPAuthenticationError:
        print("\nAUTHENTICATION FAILED")

    except Exception as e:
        print(f"\nAn error occurred: {e}")

today = datetime.now()
time = (today + timedelta(hours = 5, minutes = 30)).time()
date = today.date()

print("time: ", time, " Date: ",date)

fy = ''
if date > datetime.strptime(f'31-03-{date.year}', '%d-%m-%Y').date() :
  fy = f'{date.year}-{str(date.year+1)[2:]}'
else:
  fy = f'{date.year -1}-{str(date.year)[2:]}'

# Fetching information from API
ipo = reportApi.format(reportCode = 394, month = date.month, year = date.year, fy = fy)
gmp = reportApi.format(reportCode = 331, month = date.month, year = date.year, fy = fy)
sub = reportApi.format(reportCode = 333, month = date.month, year = date.year, fy = fy)

# Selecting and Renaming Columns
Ipo = pd.DataFrame(json.loads(requests.get(ipo).content)['reportTableData'])
Gmp = pd.DataFrame(json.loads(requests.get(gmp).content)['reportTableData'])
Sub = pd.DataFrame(json.loads(requests.get(sub).content)['reportTableData'])
print(Sub.head())
ipoCols = ["IPO", "IPO Size",   "P/E",  "IPO Price",    "Lot",  "~id", "~Srt_Open", "~Srt_Close",   "~Srt_BoA_Dt",  "~Str_Listing", "~URLRewrite_Folder_Name"]
gmpCols = ["Sub",   "~id",  "Updated-On",   "~urlrewrite_folder_name",  "~gmp_percent_calc"]
subCols = ["Total", "QIB",  "SHNI", "BHNI", "NII",  "RII",  "~id",  "~URLRewrite_Folder_Name"]

ipoColsRenamed = {"IPO":"Issuer Company","IPO Size": "IPO Size","P/E":'PE',"~id": 'id', "~Srt_Open": "Open", "~Srt_Close": "Close", "~Srt_BoA_Dt": "BoA", "~Str_Listing": "Listing",  "~URLRewrite_Folder_Name": "link"}
gmpColsRenamed = {"~id": 'id', "~urlrewrite_folder_name":"gmplink", "~gmp_percent_calc":"GMP"}
subColsRenamed = {"~id": 'id',  "~URLRewrite_Folder_Name": "sublink"}

ipoTable = Ipo[ipoCols].rename(columns = ipoColsRenamed)
subTable = Sub[subCols].rename(columns = subColsRenamed)
gmpTable = Gmp[gmpCols].rename(columns = gmpColsRenamed)

# Cleaning and transforming values
ipoTable['IPO Size'] = ipoTable['IPO Size'].apply(lambda x: x.replace('&#8377;','').replace(' Cr','').replace(' Shares',''))
ipoTable["Issuer Company"] = ipoTable["Issuer Company"].str.replace(' IPO','')
ipoTable['Open'] = ipoTable['Open'].apply(lambda x: datetime.strptime(x, "%Y-%m-%d").date())
ipoTable['Close'] = ipoTable['Close'].apply(lambda x: datetime.strptime(x, "%Y-%m-%d").date())
ipoTable['BoA'] = ipoTable['BoA'].apply(lambda x: datetime.strptime(x, "%Y-%m-%d").date())
ipoTable['Listing'] = ipoTable['Listing'].apply(lambda x: datetime.strptime(x, "%Y-%m-%d").date())

gmpTable['GMP'] = gmpTable['GMP'].apply(lambda x: float(str(x if x != '' else '0')))
subTable['Total'] = subTable['Total'].apply(lambda x: bs(x,'html.parser').find('b').get_text())
subTable['Subscribed'] = subTable['Total'] + subTable['RII'].apply(lambda x: f' (RII: {x})')

# Filtering to Active and Upcoming
upcoming = ipoTable[ipoTable['Open'] > date]
ipoTable = ipoTable[(ipoTable['Open'] <= date) & (ipoTable['Close'] >= date)] #Most Imp change from 'and' to using '&'

ipoTable = ipoTable[ipoTable["IPO Price"] != ""]

# Merging tables 
ipoTable = ipoTable.merge(gmpTable[['GMP','id']], on = 'id', how='left')
ipoTable = ipoTable.merge(subTable[['Subscribed','id']], on = 'id', how='left')
ipoTable = ipoTable.merge(subTable[['RII','id']], on = 'id', how='left')
ipoTable = ipoTable.sort_values(by=['Close','GMP'], ascending=[True, False])

upcoming = upcoming.merge(gmpTable[['GMP','id']], on = 'id', how='left')
upcoming = upcoming.fillna(0.0)
upcoming = upcoming.sort_values(by=['Close','GMP'], ascending=[True, False])
upcoming['Open'] = upcoming['Open'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))
upcoming['Close'] = upcoming['Close'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))
upcoming['BoA'] = upcoming['BoA'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))


# Preparing subject for email
closing = len(ipoTable[ipoTable['Close'] == date])
starting = len(ipoTable[ipoTable['Open'] == date])
totalIpo = len(ipoTable)

title = ''

title_parts = []

if closing:
    title_parts.append(f"{closing} IPO{'s' if closing > 1 else ''} closing")
if starting:
    title_parts.append(f"{starting} IPO{'s' if starting > 1 else ''} starting")

if title_parts:
    title = " and ".join(title_parts) + f" today — {totalIpo} IPOs live in total"
else:
    title = f"{totalIpo} IPO{'s are' if totalIpo > 1 else ' is'} live today"


# Converting Dates to string for better representation
ipoTable['Open'] = ipoTable['Open'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))
ipoTable['Close'] = ipoTable['Close'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))
ipoTable['BoA'] = ipoTable['BoA'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))
ipoTable['Listing'] = ipoTable['Listing'].apply(lambda x: datetime.strftime(x,"%d-%m-%Y"))


#Prepare a dictionary to hold more detailed information for each company moreInfo{company : {}}
moreInfo = {}
refund = []

for index,row in ipoTable.iterrows():
  link  = url + row['link']
  # Loading the ipo page
  pgsoup = bs(fetch(link),'html.parser')

  # 1. Extracting Refund Date
  refund_date = "N/A"
  timeline_div = pgsoup.find('div', id='timeline')
  
  if timeline_div:
	  # Position 4 in the timeline corresponds to Refunds Initiated
	  refund_pos_meta = timeline_div.find('meta', attrs={'itemprop': 'position', 'content': '4'})
	  if refund_pos_meta:
		  tl_item = refund_pos_meta.find_parent('div', class_='tl-item')
		  if tl_item:
			  date_meta = tl_item.find('meta', attrs={'itemprop': 'description'})
			  if date_meta and date_meta.get('content'):
				  refund_date = date_meta['content']
			  else:
				  date_div = tl_item.find('div', class_='tl-date')
				  if date_div:
					  refund_date = date_div.get_text(strip=True)

  try:
	  refund.append(datetime.strftime(datetime.strptime(refund_date.replace('th','').replace('nd','').replace('rd','').replace('st',''), '%d %b %Y').date(), '%d-%m-%Y'))
  except:
	  refund.append('-')
   

#preparing tables for template
ipoTable['Refund'] = refund
ipoTable = ipoTable.drop(columns=['link', 'Listing', 'id', 'PE','Lot','RII','BoA'])
ipoTable = ipoTable[['Issuer Company', 'Open', 'Close', 'Refund', 'IPO Size', 'IPO Price', 'GMP','Subscribed']]
ipoTable['Subscribed'] = ipoTable['Subscribed'].fillna('0.0')
ipotable = ipoTable.to_dict(orient='split')

upcoming = upcoming.drop(columns=['link', 'Listing', 'id','Lot'])
upcoming = upcoming[['Issuer Company', 'Open', 'Close', 'BoA', 'IPO Size', 'IPO Price', 'GMP','PE']]
upcomingtable = upcoming.to_dict(orient='split')

"""
	Variables used in template:
	1. ipotable = ipoTable.to_dict(orient='split') where ipoTable has no links
	2. moreInfo as it is
	3. activeIPO = len(ipoTable)
	4. date = dtetime.now().date()
	5. upcomingtable = upcoming.to_dict(orient='split)
"""

#Render the collected information into an HTML email template.

availIPO = """
	<!DOCTYPE html>
	<html lang="en">
	<head>
		<meta charset="utf-8"/>
		<meta content="width=device-width, initial-scale=1.0" name="viewport"/>
		<title>
		Active Mainboard IPOs
		</title>
	</head>
	<body style="margin: 0; padding: 0; width: 100% !important; -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; background-color: #f4f4f4; font-family: Arial, 'Helvetica Neue', Helvetica, sans-serif; color: #000000;">
		<table border="0" cellpadding="0" cellspacing="0" width="100%">
		<tr>
		<td align="center" style="padding: 20px 0;">
		<table border="0" cellpadding="0" cellspacing="0" class="wrapper" style="max-width: 900px; margin: 0 auto;" width="900">
			<tr>
			<td align="center" style="padding: 0 10px;">
				<div class="header" style="padding: 50px 20px; text-align: center;">
				<h1 style="margin: 0; font-size: 32px; font-weight: 700; color: #000000;">
					Active Mainboard IPOs
				</h1>
				{% if activeIPO !=0 %}
				<p style="margin: 10px 0 0; font-size: 16px; color: #333333; line-height: 1.6;">
				As of {{date.strftime("%d-%m-%Y")}} {{time.strftime("%H:%M:%S")}}, total {{activeIPO}} IPOs are live.
				</p>
				{% endif %}
				</div>
				<!-- Main IPO Table inside its own Card -->
				<table border="0" cellpadding="0" cellspacing="0" width="100%">
				<tr>
				<td class="main-table-card" style="background-color: #ffffff; border-radius: 12px; box-shadow: 0 10px 40px rgba(0, 0, 0, 0.08);">

				<table border="0" cellpadding="0" cellspacing="0" class="report-container" style="border: 1px solid #dddddd; border-radius: 10px; overflow: hidden;" width="100%">
					
				{% if activeIPO != 0 %}
				<thead>
					<tr>
						{% for data in ipotable['columns'] %}
						<th align="left" style="font-size: 16px; text-align: left; padding: 12px 15px; text-transform: uppercase; letter-spacing: 0.5px; background-color: #000000; color: #ffffff; font-weight: 600; border: none;">
						{{data}}
						</th>
						{% endfor %}
					</tr>
					</thead>
					<tbody>
					{% for row in ipotable['data'] %}
					<tr>
						<td style="padding: 12px 15px; vertical-align: top; font-size: 16px; font-weight:600; border-bottom: 1px solid #dddddd; color: #555;">
						{{ row[0] }}
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[1] }}
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[2] }}
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[3] }}
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						₹{{ row[4] }} Cr
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[5] }}
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[6] }}%
						</td>
						<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
						{{ row[7] }}
						</td>
					</tr>
					{% endfor %}
					</tbody>
				{% else %}
				<thead>
						<th align="left" style="font-size: 16px; text-align: left; padding: 12px 15px; text-transform: uppercase; letter-spacing: 0.5px; background-color: #000000; color: #ffffff; font-weight: 600; border: none;"></th>
				</thead>
				<tbody>
				<tr>
						<td class="details-description" style="font-size: 16px; line-height: 1.7; color: #333333; text-align: center; padding: 25px;">
								<p>As of {{ date.strftime("%d-%m-%Y") }} {{time.strftime("%H:%M:%S")}}, no IPOs are live.</p>
						</td>
				</tr>
				</tbody>
				{% endif %}
				</table>
				</td>
				</tr>
				</table>

				<!-- Spacer -->
				<table border="0" cellpadding="0" cellspacing="0" width="100%">
				<tr>
				<td height="30" style="font-size: 30px; line-height: 30px;">
				</td>
				</tr>

				<!--- Upcoming Table --->
				<table border="0" cellpadding="0" cellspacing="0" width="100%">
				<div class="header" style="padding: 50px 20px 10px; text-align: center;">
				<h1 style="margin: 0; font-size: 32px; font-weight: 700; color: #000000;">
				Upcoming Mainboard IPOs
				</h1>
				</div>
				<tr>
				<td class="main-table-card" style="background-color: #ffffff; border-radius: 12px; box-shadow: 0 10px 40px rgba(0, 0, 0, 0.08);">

					<table border="0" cellpadding="0" cellspacing="0" class="report-container" style="border: 1px solid #dddddd; border-radius: 10px; overflow: hidden;" width="100%">
					{% if upcominglen != 0 %}
						<thead>
						<tr>
							{% for data in upcomingtable['columns'] %}
							<th align="left" style="font-size: 16px; text-align: left; padding: 12px 15px; text-transform: uppercase; letter-spacing: 0.5px; background-color: #000000; color: #ffffff; font-weight: 600; border: none;">
							{{data}}
							</th>
							{% endfor %}
						</tr>
						</thead>
						<tbody>
						{% for row in upcomingtable['data'] %}
						<tr>
							<td style="padding: 12px 15px; vertical-align: top; font-size: 16px; font-weight:600; border-bottom: 1px solid #dddddd; color: #555;">
							{{ row[0] }}
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[1] }}
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[2] }}
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[3] }}
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							₹{{ row[4] }} Cr
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[5] }}
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[6] }}%
							</td>
							<td style="padding: 15px 12px; vertical-align: top; font-size: 16px; border-bottom: 1px solid #dddddd; color: #555; white-space: nowrap;">
							{{ row[7] }}
							</td>
						</tr>
						{% endfor %}
					</tbody>
				{% else %}
				<thead>
						<th align="left" style="font-size: 16px; text-align: left; padding: 12px 15px; text-transform: uppercase; letter-spacing: 0.5px; background-color: #000000; color: #ffffff; font-weight: 600; border: none;"></th>
				</thead>
				<tbody>
				<tr>
						<td class="details-description" style="font-size: 16px; line-height: 1.7; color: #333333; text-align: center; padding: 25px;">
								<p>As of {{ date.strftime("%d-%m-%Y") }} {{time.strftime("%H:%M:%S")}}, there are no upcoming IPOs</p>
						</td>
				</tr>
				</tbody>
				{% endif %}
				</table>

				</td>
				</tr>
				</table>

				<!-- Request Updated Info Button -->
				<table border="0" cellpadding="0" cellspacing="0" width="100%">
					<tr>
						<td align="center" style="padding: 40px 0 30px;">
							<table border="0" cellpadding="0" cellspacing="0">
								<tr>
									<td align="center" style="border-radius: 6px; background-color: #000000;">
										<a id = "updateBtn" href="{{updateurl}}" target="_blank" style="display: inline-block; padding: 14px 28px; font-family: Arial, 'Helvetica Neue', Helvetica, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; border-radius: 6px; background-color: #000000;">
											Request Updated IPO Information
										</a>
									</td>
								</tr>
							</table>
						</td>
					</tr>
				</table>
				
	        <!-- FOOTER START-->
	        <table border="0" cellpadding="0" cellspacing="0" width="100%" style="margin-top: 20px;">
	            <tr>
	                <td align="center" style="padding: 0 20px 50px 20px;">
	                    <!-- Thick Separator Line -->
	                    <div style="height: 4px; width: 100%; background-color: #000000; max-width: 100px; margin-bottom: 30px;"></div>
	
	                    <!-- Navigation Links -->
	                    <p style="margin: 0 0 25px 0; font-size: 13px; font-weight: 700; letter-spacing: 1px; text-transform: uppercase;">
	                        <a href="https://drive.google.com/file/d/1jnoCaOhTFBV1Imu_NSIs_pM8pjAPRIDB/view?usp=sharing" style="text-decoration: none; color: #000000; border-bottom: 2px solid #000000; padding-bottom: 2px;">Disclaimer</a>
	                        <span style="padding: 0 25px; color: #cccccc;">|</span>
	                        <a href="https://f2792238.sibforms.com/serve/MUIFALPKgXs7hLhhjLehz-MYAHTyFvj3mDWIQp8fVMI6mfOIZzJCZIFqYc1iN3wmC93-rqAkVoe-cSxyFkgIxdXPVF6u15Cj1Nwtq5thPBXfTvTj-PpBX4TnUtu305bjt5c0oj4Fd5sVTMDB3fw_2EaaVW2oN-sloWDAT8wdM7-Sj7y_WgIWvVdCp2_jXwTmRioQgsOUkBj3FAiBew==" style="text-decoration: none; color: #000000; border-bottom: 2px solid #000000; padding-bottom: 2px;">Unsubscribe</a>
	                    </p>
	
	                    <!-- Disclaimer Text -->
	                    <p style="margin: 0 auto 20px auto; font-size: 12px; line-height: 1.8; color: #777777; max-width: 800px; text-align: center;">
	                        <strong style="color: #000000;">Disclaimer:</strong> This service provides consolidated information from publicly available sources believed to be reliable, but we do not guarantee its accuracy or completeness. All dates (Refund, Allotment, Listing) are tentative. We do not trade in or advise Gray Market Premium (GMP) trading. The 'About' sections are AI-summarized. We are not registered with SEBI as a research analyst or investment advisor. This is not financial advice, an endorsement, or a recommendation. All information is for informational purposes only. Please conduct your own due diligence by referring to the Red Herring Prospectus (RHP), official exchange websites (NSE/BSE), and official websites of respective companies.
	                    </p>
	
	                    <!-- Automated Note -->
	                    <p style="margin: 0; font-size: 12px; color: #aaaaaa; text-transform: uppercase; letter-spacing: 0.5px;">
	                        This is an automated report &mdash; please do not reply.
	                    </p>
	                </td>
	            </tr>
	        </table>
	        <!--- FOOTER END --->
			
			</td>
			</tr>
		</table>
		</td>
		</tr>
		</table>
	</body>
	</html>
"""

noIPO = """
	<!DOCTYPE html>
	<html lang="en">
	<head>
		<meta charset="utf-8"/>
		<meta content="width=device-width, initial-scale=1.0" name="viewport"/>
		<title>Active Mainboard IPOs</title>
	</head>
	<body style="margin: 0; padding: 0; width: 100% !important; -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; background-color: #f4f4f4; font-family: Arial, 'Helvetica Neue', Helvetica, sans-serif; color: #000000;">
		<table border="0" cellpadding="0" cellspacing="0" width="100%">
			<tr>
				<td align="center" style="padding: 20px 0;">
					<table border="0" cellpadding="0" cellspacing="0" class="wrapper" style="max-width: 900px; margin: 0 auto;" width="900">
						<tr>
							<td align="center" style="padding: 0 10px;">
								<!-- Header Section -->
								<div class="header" style="padding: 50px 20px; text-align: center;">
									<h1 style="margin: 0; font-size: 32px; font-weight: 700; color: #000000;">
										Active Mainboard IPOs
									</h1>
									<p style="margin: 10px 0 0; font-size: 16px; color: #333333; line-height: 1.6;">
										As of {{date.strftime("%d-%m-%Y")}} {{time.strftime("%H:%M:%S")}}
									</p>
								</div>

								<!-- Status Card -->
								<table border="0" cellpadding="0" cellspacing="0" width="100%">
									<tr>
										<td class="main-table-card" style="background-color: #ffffff; border-radius: 12px; box-shadow: 0 10px 40px rgba(0, 0, 0, 0.08);">
											<table border="0" cellpadding="0" cellspacing="0" class="report-container" style="border: 1px solid #dddddd; border-radius: 10px; overflow: hidden;" width="100%">
												<thead>
													<tr>
														<th align="left" style="font-size: 16px; text-align: left; padding: 12px 15px; text-transform: uppercase; letter-spacing: 0.5px; background-color: #000000; color: #ffffff; font-weight: 600; border: none;"></th>
													</tr>
												</thead>
												<tbody>
													<tr>
														<td style="padding: 40px 15px; vertical-align: top; font-size: 16px; text-align: center; color: #555;">
															<h3 style="margin: 0 0 20px; color: #000000; font-size: 22px;">
																No IPOs Currently Active or Upcoming
															</h3>
															<p style="margin: 0; color: #666666; line-height: 1.6;">
																There are 0 active IPOs trading in the market and 0 upcoming IPOs scheduled for launch.
															</p>
														</td>
													</tr>
												</tbody>
											</table>
										</td>
									</tr>
								</table>

								<!-- Request Updated Info Button -->
								<table border="0" cellpadding="0" cellspacing="0" width="100%">
									<tr>
										<td align="center" style="padding: 40px 0 30px;">
											<table border="0" cellpadding="0" cellspacing="0">
												<tr>
													<td align="center" style="border-radius: 6px; background-color: #000000;">
														<a id = "updateBtn" href="{{updateurl}}" target="_blank" style="display: inline-block; padding: 14px 28px; font-family: Arial, 'Helvetica Neue', Helvetica, sans-serif; font-size: 16px; font-weight: 600; color: #ffffff; text-decoration: none; border-radius: 6px; background-color: #000000;">
															Request Updated IPO Information
														</a>
													</td>
												</tr>
											</table>
										</td>
									</tr>
								</table>

						        <!-- FOOTER START-->
						        <table border="0" cellpadding="0" cellspacing="0" width="100%" style="margin-top: 20px;">
						            <tr>
						                <td align="center" style="padding: 0 20px 50px 20px;">
						                    <!-- Thick Separator Line -->
						                    <div style="height: 4px; width: 100%; background-color: #000000; max-width: 100px; margin-bottom: 30px;"></div>
						
						                    <!-- Navigation Links -->
						                    <p style="margin: 0 0 25px 0; font-size: 13px; font-weight: 700; letter-spacing: 1px; text-transform: uppercase;">
						                        <a href="#Disclaimer" style="text-decoration: none; color: #000000; border-bottom: 2px solid #000000; padding-bottom: 2px;">Disclaimer</a>
						                        <span style="padding: 0 25px; color: #cccccc;">|</span>
						                        <a href="https://f2792238.sibforms.com/serve/MUIFALPKgXs7hLhhjLehz-MYAHTyFvj3mDWIQp8fVMI6mfOIZzJCZIFqYc1iN3wmC93-rqAkVoe-cSxyFkgIxdXPVF6u15Cj1Nwtq5thPBXfTvTj-PpBX4TnUtu305bjt5c0oj4Fd5sVTMDB3fw_2EaaVW2oN-sloWDAT8wdM7-Sj7y_WgIWvVdCp2_jXwTmRioQgsOUkBj3FAiBew==" style="text-decoration: none; color: #000000; border-bottom: 2px solid #000000; padding-bottom: 2px;">Unsubscribe</a>
						                    </p>
						
						                    <!-- Disclaimer Text -->
						                    <p style="margin: 0 auto 20px auto; font-size: 12px; line-height: 1.8; color: #777777; max-width: 800px; text-align: center;">
						                        <strong style="color: #000000;">Disclaimer:</strong> This service provides consolidated information from publicly available sources believed to be reliable, but we do not guarantee its accuracy or completeness. All dates (Refund, Allotment, Listing) are tentative. We do not trade in or advise Gray Market Premium (GMP) trading. The 'About' sections are AI-summarized. We are not registered with SEBI as a research analyst or investment advisor. This is not financial advice, an endorsement, or a recommendation. All information is for informational purposes only. Please conduct your own due diligence by referring to the Red Herring Prospectus (RHP), official exchange websites (NSE/BSE), and official websites of respective companies.
						                    </p>
						
						                    <!-- Automated Note -->
						                    <p style="margin: 0; font-size: 12px; color: #aaaaaa; text-transform: uppercase; letter-spacing: 0.5px;">
						                        This is an automated report &mdash; please do not reply.
						                    </p>
						                </td>
						            </tr>
						        </table>
						        <!--- FOOTER END --->
			
							</td>
						</tr>
					</table>
				</td>
			</tr>
		</table>
	</body>
	</html>
"""
if not RECEIVER_EMAIL.empty:
	if (len(ipoTable) + len(upcoming)):
		template = Template(availIPO)
		finalHTML = template.render(date = date, time = time, ipotable = ipotable, moreInfo = moreInfo, activeIPO = totalIpo, upcomingtable = upcomingtable, upcominglen = len(upcoming), updateurl = updateurl)
		send_email(finalHTML,title)

	else:
		template = Template(noIPO)
		finalHTML = template.render(date= date, time = time, updateurl = updateurl)
		send_email(finalHTML,"No Active or Upcoming IPOs")

	qp= {
			"id":f"in.({",".join([ str(id) for id in list(receivers['id']) ])})"
	}

	response2 = requests.delete(dbUrl, headers=dbheaders, params=qp )
	print(response2.status_code)

else:
	print("QUEUE is Empty!")
