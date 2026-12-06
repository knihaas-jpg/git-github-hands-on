# OJT Submission Checklist

## 1st Month Milestone - Video Submission

Use [VIDEO_SUBMISSION_SCRIPT.md](VIDEO_SUBMISSION_SCRIPT.md) while recording.

Before recording:

1. Install dependencies and start the app.
2. Open the GitHub repository in the browser.
3. Open the project in VS Code.
4. Prepare a sample page containing an image without alt text and a vague link.
5. Close unrelated tabs and notifications.

After recording:

1. Export or upload the video in MP4 format.
2. Keep the complete screen recording and voice audio audible.
3. Verify that no setup step or code explanation is cut off.
4. Submit the video link in the 1st Month Milestone task.

## Project Demo Video Submission

Demonstrate:

- Project purpose and user problem
- Project setup and important features
- Registration and sign-in
- Creating or editing a page
- Running an accessibility audit
- Applying supported fixes
- Contrast checking
- Publishing and viewing the public page
- Running automated tests

Submit the URL for the demo video in the Project Demo Video task.

## Project Deployment Link Submission

1. Create or connect a GitHub repository.
2. Deploy the project using [render.yaml](render.yaml).
3. Set `DJANGO_ALLOWED_HOSTS` to the deployed hostname.
4. Set `DJANGO_DEBUG=false`.
5. Generate or set `DJANGO_SECRET_KEY`.
6. Open the deployed `/` URL.
7. Register a new account and create a sample page.
8. Run an audit and verify the public page.
9. Submit the deployed HTTPS URL.

Recommended environment variables:

```text
DJANGO_DEBUG=false
DJANGO_ALLOWED_HOSTS=<your-app>.onrender.com
DJANGO_SECRET_KEY=<long-random-secret>
```

## Final OJT PPT Submission

The existing final presentation is:

- [OJT_Final_Presentation.pptx](OJT_Final_Presentation.pptx)

Before submission:

1. Add the GitHub repository URL.
2. Add the deployed application URL.
3. Add the final demo-video URL.
4. Confirm that screenshots use the final interface.
5. Confirm that testing and contribution sections match the implementation.
