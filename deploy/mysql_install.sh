#!/bin/bash
# 用户态 MySQL 8 部署脚本（免 root）
set -e
cd "$HOME"

US="https://mirrors.tuna.tsinghua.edu.cn/mysql/downloads/MySQL-8.0/mysql-8.0.36-linux-glibc2.17-x86_64.tar.xz"
US2="https://cdn.mysql.com/Downloads/MySQL-8.0/mysql-8.0.36-linux-glibc2.17-x86_64.tar.xz"

mkdir -p ~/mysql ~/mysql-data ~/mysql-run
if [ -d ~/mysql/bin ]; then
  echo "MYSQL_ALREADY_EXTRACTED"
else
  if [ -f /tmp/mysql.tar.xz ] && [ -s /tmp/mysql.tar.xz ]; then
    echo "tarball exists"
  else
    echo "downloading..."
    (cd /tmp && curl -sL --max-time 300 -o mysql.tar.xz "$US") || (cd /tmp && curl -sL --max-time 300 -o mysql.tar.xz "$US2")
    ls -lh /tmp/mysql.tar.xz
  fi
  tar -xf /tmp/mysql.tar.xz -C ~/mysql --strip-components=1
  echo "EXTRACTED"
fi
echo "done_extract"
ls ~/mysql/bin/mysqld 2>&1 || echo "NO_MYSQLD"
