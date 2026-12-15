# Document intake agent demo

A document lands in SharePoint, AI reads it and fills in its details, a Copilot Studio agent asks the
uploader in Teams for whatever is missing, and the approved file goes to the right library.

Work in progress. All companies, people and documents are made up.

## Safety check

`python tools/push_check.py` must pass before every push. After cloning, switch on the hook that enforces it:
`git config core.hooksPath tools/hooks`
