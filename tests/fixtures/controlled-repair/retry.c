int retry_limit(int configured)
{
    return configured < 0 ? 2 : configured;
}
