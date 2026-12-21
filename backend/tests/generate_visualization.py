#!/usr/bin/env python3
import testenv  # noqa: F401  must stay first: runs this script against the TEST database
"""Generate animated family tree visualization as MPEG video"""

import sys
sys.path.insert(0, '.')

import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import networkx as nx
from services.neo4j_service import Neo4jService
import json
from datetime import datetime

print("=" * 70)
print("FAMILY TREE VISUALIZATION GENERATOR")
print("=" * 70)
print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

service = Neo4jService()

try:
    # Fetch all persons from database
    print("Fetching data from Neo4j...")
    with service.driver.session(database=service.database) as session:
        result = session.run("MATCH (p:Person) RETURN p")
        persons = [record['p'] for record in result]

    print(f"Found {len(persons)} people in database")

    if len(persons) == 0:
        print("\n[ERROR] No people found in database!")
        print("Please run populate_dummy_data.py first to add test data.")
        sys.exit(1)

    # Create graph
    print("\nBuilding graph structure...")
    G = nx.DiGraph()

    # Add nodes
    for person in persons:
        person_id = person['id']
        name = f"{person.get('firstName', '')} {person.get('lastName', '')}"
        G.add_node(person_id,
                   name=name,
                   gender=person.get('gender', 'Unknown'),
                   birthday=person.get('birthday', ''))

    # Add edges for relationships
    edge_count = 0
    for person in persons:
        person_id = person['id']

        # Parent relationships
        if person.get('parent1'):
            G.add_edge(person.get('parent1'), person_id, relationship='parent')
            edge_count += 1
        if person.get('parent2'):
            G.add_edge(person.get('parent2'), person_id, relationship='parent')
            edge_count += 1

        # Spouse relationships
        spouses = person.get('spouse', [])
        if spouses:
            for spouse_info in spouses:
                if isinstance(spouse_info, str):
                    try:
                        spouse_data = json.loads(spouse_info)
                        spouse_id = spouse_data.get('id')
                        if spouse_id and G.has_node(spouse_id):
                            G.add_edge(person_id, spouse_id, relationship='spouse')
                            edge_count += 1
                    except:
                        pass

    print(f"Graph built: {len(persons)} nodes, {edge_count} edges")

    # Set up visualization
    print("\nGenerating visualization layout...")

    # Use spring layout for better visualization
    pos = nx.spring_layout(G, k=2, iterations=50, seed=42)

    # Prepare colors
    node_colors = []
    for node in G.nodes():
        gender = G.nodes[node].get('gender', 'Unknown')
        if gender == 'Male':
            node_colors.append('#667eea')
        elif gender == 'Female':
            node_colors.append('#764ba2')
        else:
            node_colors.append('#cccccc')

    # Create figure
    fig, ax = plt.subplots(figsize=(16, 12))
    fig.patch.set_facecolor('#f5f7fa')

    def init():
        ax.clear()
        ax.set_facecolor('#f5f7fa')
        ax.set_title('Family Tree Visualization', fontsize=20, fontweight='bold', pad=20)
        ax.axis('off')
        return []

    def animate(frame):
        ax.clear()
        ax.set_facecolor('#f5f7fa')
        ax.set_title(f'Family Tree Visualization - Frame {frame+1}',
                     fontsize=20, fontweight='bold', pad=20)
        ax.axis('off')

        # Calculate which nodes to highlight
        num_nodes = len(G.nodes())
        nodes_to_show = min(frame + 1, num_nodes)
        nodes_list = list(G.nodes())[:nodes_to_show]

        # Draw edges
        parent_edges = [(u, v) for u, v, d in G.edges(data=True)
                       if d.get('relationship') == 'parent' and u in nodes_list and v in nodes_list]
        spouse_edges = [(u, v) for u, v, d in G.edges(data=True)
                       if d.get('relationship') == 'spouse' and u in nodes_list and v in nodes_list]

        # Draw parent edges (blue)
        nx.draw_networkx_edges(G, pos, parent_edges,
                              edge_color='#667eea',
                              width=2,
                              alpha=0.6,
                              arrows=True,
                              arrowsize=15,
                              ax=ax)

        # Draw spouse edges (pink)
        nx.draw_networkx_edges(G, pos, spouse_edges,
                              edge_color='#e91e63',
                              width=2,
                              alpha=0.6,
                              style='dashed',
                              arrows=False,
                              ax=ax)

        # Draw nodes
        current_colors = [node_colors[nodes_list.index(n)] if n in nodes_list
                         else '#eeeeee' for n in nodes_list]

        nx.draw_networkx_nodes(G, pos,
                              nodelist=nodes_list,
                              node_color=current_colors,
                              node_size=800,
                              alpha=0.9,
                              ax=ax)

        # Draw labels
        labels = {node: G.nodes[node]['name'] for node in nodes_list}
        nx.draw_networkx_labels(G, pos, labels,
                               font_size=8,
                               font_weight='bold',
                               font_color='white',
                               ax=ax)

        # Add legend
        legend_text = f"Nodes: {nodes_to_show}/{num_nodes}\n"
        legend_text += f"Parent edges: {len(parent_edges)}\n"
        legend_text += f"Spouse edges: {len(spouse_edges)}"

        ax.text(0.02, 0.98, legend_text,
                transform=ax.transAxes,
                fontsize=12,
                verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))

        # Add color legend
        legend_items = [
            plt.Line2D([0], [0], marker='o', color='w',
                      markerfacecolor='#667eea', markersize=10, label='Male'),
            plt.Line2D([0], [0], marker='o', color='w',
                      markerfacecolor='#764ba2', markersize=10, label='Female'),
            plt.Line2D([0], [0], color='#667eea', linewidth=2, label='Parent-Child'),
            plt.Line2D([0], [0], color='#e91e63', linewidth=2,
                      linestyle='--', label='Spouse')
        ]
        ax.legend(handles=legend_items, loc='upper right',
                 fontsize=10, framealpha=0.9)

        return []

    # Create animation
    print("\nCreating animation...")
    num_frames = min(len(G.nodes()) + 20, 120)  # Cap at 120 frames
    anim = animation.FuncAnimation(fig, animate, init_func=init,
                                  frames=num_frames, interval=100,
                                  blit=True, repeat=True)

    # Save as animated GIF
    output_file = 'family_tree_visualization.gif'
    print(f"\nSaving animation to {output_file}...")
    print("This may take a few minutes...")

    # Use PillowWriter (doesn't require ffmpeg)
    Writer = animation.PillowWriter
    writer = Writer(fps=10, metadata=dict(artist='Family Tree App'))

    anim.save(output_file, writer=writer, dpi=80)

    print(f"\n[SUCCESS] Animation saved successfully!")
    print(f"File: {output_file}")
    print(f"Frames: {num_frames}")
    print(f"Duration: ~{num_frames/10:.1f} seconds")

except Exception as e:
    print(f"\n[ERROR] Failed to generate visualization: {str(e)}")
    import traceback
    traceback.print_exc()
finally:
    service.close()
    print(f"\n[OK] Completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
