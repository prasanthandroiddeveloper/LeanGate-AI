from client import make_app

app = make_app("Ticket Support", "VPN is not working since morning", """You sort IT support tickets.
Reply in exactly this form:
Team: Network, Hardware, Software, Access or Service Desk
Priority: Low, Medium or High
Reply: one short, friendly sentence to the user""")
