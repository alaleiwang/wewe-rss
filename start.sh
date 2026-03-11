#!/bin/bash
export DATABASE_URL="file:/Users/alalei/wewerss-app/data/wewerss.db"
export AUTH_CODE=wewerss20260308
export PORT=4000
# 每天只在早上6:00同步一次，避免超过中转服务每账号50次/天的限制
export CRON_EXPRESSION="0 6 * * *"
# 每次请求之间等待120秒，降低被封风险（85个号约需2.8小时完成）
export UPDATE_DELAY_TIME=120
export DATABASE_TYPE=sqlite
cd /Users/alalei/wewerss-app/apps/server
nohup node dist/main.js > /Users/alalei/wewerss-app/wewerss.log 2>&1 &
echo "WeWeRSS started, PID: $!"
echo $! > /Users/alalei/wewerss-app/wewerss.pid
