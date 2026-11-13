#!/bin/bash
#SBATCH --job-name=seu-hpc-smoke
#SBATCH --partition=normal_test
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --time=00:02:00
#SBATCH --output=%x-%j.out
#SBATCH --error=%x-%j.err

# 从提交目录运行，避免依赖不存在的固定工作目录。
cd -- "$SLURM_SUBMIT_DIR" || exit 1
printf 'SMOKE_OK\n'
hostname
date
sleep 5
