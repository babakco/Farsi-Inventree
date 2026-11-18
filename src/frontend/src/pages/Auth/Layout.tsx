import { StylishText } from '@lib/components/StylishText';
import { Trans } from '@lingui/react/macro';
import {
  Box,
  Button,
  Center,
  Divider,
  Group,
  Loader,
  Paper,
  Stack,
  Text
} from '@mantine/core';
import { Outlet, useNavigate } from 'react-router-dom';
import SplashScreen from '../../components/SplashScreen';
import { doLogout } from '../../functions/auth';
import { generateUrl } from '../../functions/urls';

export default function LoginLayoutComponent() {
  return (
    <SplashScreen>
      <Center mih='100dvh' py={{ base: 28, sm: 44 }} px='md'>
        <Stack align='center' gap='lg' w='100%' maw={440}>
          <Stack align='center' gap={10}>
            <img
              src={generateUrl('/static/img/lad-logo-white.png')}
              alt='LADtelecom'
              style={{
                height: 52,
                width: 'auto',
                maxWidth: 200,
                objectFit: 'contain',
                filter: 'drop-shadow(0 4px 14px rgba(0, 0, 0, 0.45))'
              }}
            />
            <Text
              fw={700}
              fz={{ base: 18, sm: 22 }}
              c='#f8fafc'
              ta='center'
              style={{
                textShadow: '0 2px 10px rgba(0, 0, 0, 0.5)',
                letterSpacing: '-0.01em'
              }}
            >
              سامانه انبار و تولید شرکت لاد ارتباط قشم
            </Text>
          </Stack>
          <Box w='100%'>
            <Outlet />
          </Box>
        </Stack>
      </Center>
    </SplashScreen>
  );
}

export function Wrapper({
  children,
  titleText,
  logOff = false,
  loader = false,
  smallPadding = false
}: Readonly<{
  children?: React.ReactNode;
  titleText: string;
  logOff?: boolean;
  loader?: boolean;
  smallPadding?: boolean;
}>) {
  const navigate = useNavigate();

  return (
    <Paper p={{ base: 'lg', sm: 'xl' }} radius='md' withBorder w='100%' shadow='xl'>
      <Stack gap={smallPadding ? 0 : 'md'}>
        <StylishText size='xl'>{titleText}</StylishText>
        <Divider p='xs' />
        {loader && (
          <Group justify='center'>
            <Loader />
          </Group>
        )}
        {children}
        {logOff && (
          <>
            <Divider p='xs' />
            <Button onClick={() => doLogout(navigate)} color='red'>
              <Trans>Log off</Trans>
            </Button>
          </>
        )}
      </Stack>
    </Paper>
  );
}
