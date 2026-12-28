# Connect this PC to the channel

Use the Windows account that owns D:\coding\automation. Keep all passwords, email links, verification codes, OAuth files and tokens private. Skip billing and paid trials. Stop if any setup page requires payment.

## 1. Automation Anywhere Community Edition

1. [Sign up for Community Edition](https://www.automationanywhere.com/products/enterprise/community-edition) and verify your email. Sign in using the Control Room address in your welcome email. Bookmark the base URL without invitation parameters.
2. Open **Devices → Connect local device**. Download the Bot Agent offered by your Control Room. Follow the [Windows registration steps](https://docs.automationanywhere.com/r/automation-360/cloud-add-local-device) for the browser extension, installation and registration. Confirm this PC shows as connected in Devices.
3. Follow the [Task Bot instructions](rpa/automation-anywhere.md) to call the shared worker. Test Preflight and Report before production. If the Python action is unavailable, use the documented PowerShell process action.

[Community Edition](https://docs.automationanywhere.com/r/automation-360/cloud-community-capacity) requires manual starts. For automatic daily generation, the local Python worker can run independently through Windows Task Scheduler after acceptance. Leave triggers disabled while testing. Use only one production trigger.

## 2. UiPath Studio and Robot

1. Open UiPath Studio from Windows Start and sign in to your UiPath Automation Cloud account using the free plan. If prompted for a tenant, use the one containing your automation workspace. Verify the Robot connection in Assistant.
2. Open [rpa/project.json](rpa/project.json) in Studio. Restore dependencies. Select Validate Project.
3. Set in_Root to D:\coding\automation. Use Preflight as in_Mode and run Main.xaml. Inspect out_Report for any FAIL or MANUAL checks. Run again with Report. See the [workflow arguments](rpa/uipath.md). A local preflight alone does not establish native execution.

## 3. YouTube desktop client

1. Sign in with the Google account managing your channel. [Create a Google Cloud project](https://console.cloud.google.com/projectcreate) named World in Context or select your own existing project. Use the same project throughout.
2. Open [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com) and click **Enable**.
3. In [Google Auth Platform](https://console.cloud.google.com/auth/overview), choose **Get started** if prompted. Enter World in Context as the app name, your support email, External audience and your contact email. Review the terms yourself. Under [Audience](https://console.cloud.google.com/auth/audience), keep Testing and add the channel owner's Google email under Test users.
4. Under [Data Access](https://console.cloud.google.com/auth/scopes), add the two YouTube scopes and save. The helper requests https://www.googleapis.com/auth/youtube.readonly to check the channel and https://www.googleapis.com/auth/youtube.upload for later authorized uploads.
5. In [Clients](https://console.cloud.google.com/auth/clients), choose **Create client → Desktop app**. Name it World in Context Windows. Download the JSON at creation to your private Downloads folder outside the repository. A web client or API key will not work. [Google instructions](https://developers.google.com/workspace/guides/create-credentials)
6. Double-click [Connect YouTube.cmd](Connect%20YouTube.cmd) in File Explorer. Select the downloaded JSON. Complete Google's consent in your browser within three minutes. Check the channel name and ID in the local confirmation window. Decline if the channel is wrong. Only a confirmed connection replaces the saved entry in Windows Credential Manager.
7. Keep the original JSON private. The worker uses the saved connection. With External Testing, [Google expires refresh tokens after seven days](https://developers.google.com/identity/protocols/oauth2) for these permissions. Reconnect as needed. Resolve consent status before relying on long-running uploads.

**Connecting never uploads a video.** The setup process temporarily enables its own OAuth calls. The review studio and scheduled worker retain their defaults. A channel check consumes a local API reservation. If Google returns 403, check API enablement, test users and selected channel.

## 4. Review before release

Open [Start Review.cmd](Start%20Review.cmd) or the [running review studio](http://127.0.0.1:8766/dashboard/). Watch each video. Check sources, dates, subtitles, voice rights, thumbnail, title and description. Only a human can approve it. After [acceptance](PHASE4_RUNBOOK.md), give separate explicit authorization for a specific private upload and for any later public scheduling. No bot should infer either permission from login or approval.
